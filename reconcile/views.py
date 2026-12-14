import json
import logging
from datetime import datetime
from typing import Tuple

import pandas as pd
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.http import HttpResponse
from django.shortcuts import redirect, render
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from .forms import DateFilterForm, ReconciliationForm
from .models import Reconciliation

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ['transaction_reference', 'amount', 'status', 'date', 'currency', 'customer_id']
COMPARED_COLUMNS = ['amount', 'status', 'currency', 'customer_id']


def validate_file(file):
    if not file.name.endswith('.csv'):
        raise ValueError("Invalid file type. Only CSV files are allowed.")
    if file.size == 0:
        raise ValueError("File is empty.")


def check_columns(internal_df: pd.DataFrame, provider_df: pd.DataFrame):
    if not all(col in internal_df.columns for col in REQUIRED_COLUMNS):
        raise ValueError("Internal file is missing required columns.")
    if not all(col in provider_df.columns for col in REQUIRED_COLUMNS):
        raise ValueError("Provider file is missing required columns.")


def load_frames(reconciliation: Reconciliation) -> Tuple[pd.DataFrame, pd.DataFrame]:
    internal_df = pd.read_csv(reconciliation.internal_file.path)
    provider_df = pd.read_csv(reconciliation.provider_file.path)
    return internal_df, provider_df


def process_reconciliation(internal_df: pd.DataFrame, provider_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    try:
        check_columns(internal_df, provider_df)

        # Compare these as text so 1 and "1" don't look different
        for col in ['transaction_reference', 'currency', 'customer_id']:
            internal_df[col] = internal_df[col].astype(str)
            provider_df[col] = provider_df[col].astype(str)

        merged = internal_df.merge(
            provider_df,
            on='transaction_reference',
            how='outer',
            suffixes=('_internal', '_provider'),
            indicator=True,
        )
        matches = merged[merged['_merge'] == 'both'].copy()
        internal_only = merged[merged['_merge'] == 'left_only']
        provider_only = merged[merged['_merge'] == 'right_only']

        # Flag each field that differs between the two sides
        for col in COMPARED_COLUMNS:
            matches[f'{col}_mismatch'] = matches[f'{col}_internal'] != matches[f'{col}_provider']

        mismatch_flags = [f'{col}_mismatch' for col in COMPARED_COLUMNS]
        has_mismatch = matches[mismatch_flags].any(axis=1)

        return matches[~has_mismatch], matches[has_mismatch], internal_only, provider_only
    except Exception as e:
        logger.error(f"Error processing reconciliation: {str(e)}")
        raise ValueError(f"Error processing reconciliation: {str(e)}")


def generate_pdf(true_matches: pd.DataFrame, mismatched_matches: pd.DataFrame, internal_only: pd.DataFrame, provider_only: pd.DataFrame) -> HttpResponse:
    try:
        response = HttpResponse(content_type='application/pdf')
        doc = SimpleDocTemplate(response, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()

        elements.append(Paragraph("Reconciliation Report", styles['Title']))
        elements.append(Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))

        def create_table(df: pd.DataFrame, title: str):
            elements.append(Paragraph(title, styles['Heading2']))
            if df.empty:
                elements.append(Paragraph("No data available.", styles['Normal']))
                return
            data = [df.columns.tolist()] + df.values.tolist()
            table = Table(data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ]))
            elements.append(table)

        create_table(true_matches, "True Matches")
        create_table(mismatched_matches, "Mismatched Matches")
        create_table(internal_only, "Internal Only")
        create_table(provider_only, "Provider Only")

        doc.build(elements)
        return response
    except Exception as e:
        logger.error(f"Error generating PDF: {str(e)}")
        raise ValueError(f"Error generating PDF: {str(e)}")


def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, request.POST)
        if form.is_valid():
            user = authenticate(
                username=form.cleaned_data.get('username'),
                password=form.cleaned_data.get('password'),
            )
            if user is not None:
                login(request, user)
                return redirect('dashboard')
    else:
        form = AuthenticationForm()
    return render(request, 'login.html', {'form': form})


@login_required
def dashboard(request):
    return render(request, 'dashboard.html')


@login_required
def upload_files(request):
    if request.method == 'POST':
        form = ReconciliationForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                validate_file(request.FILES['internal_file'])
                validate_file(request.FILES['provider_file'])

                reconciliation = form.save(commit=False)
                reconciliation.user = request.user
                reconciliation.save()
                return redirect('reconciliation_results', reconciliation_id=reconciliation.id)
            except Exception as e:
                logger.error(f"Error uploading files: {str(e)}")
                return render(request, 'upload.html', {'form': form, 'error': str(e)})
    else:
        form = ReconciliationForm()
    return render(request, 'upload.html', {'form': form})


@login_required
def reconciliation_results(request, reconciliation_id: int):
    try:
        reconciliation = Reconciliation.objects.get(id=reconciliation_id, user=request.user)
        filter_form = DateFilterForm(request.GET)
        internal_df, provider_df = load_frames(reconciliation)
        check_columns(internal_df, provider_df)

        # Only narrow by date when both ends are given
        if filter_form.is_valid() and filter_form.cleaned_data['start_date'] and filter_form.cleaned_data['end_date']:
            start_date = filter_form.cleaned_data['start_date']
            end_date = filter_form.cleaned_data['end_date']
            internal_df['date'] = pd.to_datetime(internal_df['date'])
            internal_df = internal_df[(internal_df['date'] >= pd.Timestamp(start_date)) & (internal_df['date'] <= pd.Timestamp(end_date))]
            provider_df['date'] = pd.to_datetime(provider_df['date'])
            provider_df = provider_df[(provider_df['date'] >= pd.Timestamp(start_date)) & (provider_df['date'] <= pd.Timestamp(end_date))]

        true_matches, mismatched_matches, internal_only, provider_only = process_reconciliation(internal_df, provider_df)

        chart_data = {
            'labels': ['True Matches', 'Mismatched Matches', 'Internal Only', 'Provider Only'],
            'counts': [len(true_matches), len(mismatched_matches), len(internal_only), len(provider_only)],
        }

        context = {
            'reconciliation': reconciliation,
            'true_matches': true_matches.to_dict('records'),
            'mismatched_matches': mismatched_matches.to_dict('records'),
            'internal_only': internal_only.to_dict('records'),
            'provider_only': provider_only.to_dict('records'),
            'chart_data': json.dumps(chart_data),
            'filter_form': filter_form,
            'reconciliation_id': reconciliation_id,
        }
        return render(request, 'results.html', context)
    except Exception as e:
        logger.error(f"Error getting reconciliation results: {str(e)}")
        return render(request, 'results.html', {'error': str(e)})


@login_required
def export_category(request, reconciliation_id: int, category: str):
    try:
        reconciliation = Reconciliation.objects.get(id=reconciliation_id, user=request.user)
        internal_df, provider_df = load_frames(reconciliation)

        true_matches, mismatched_matches, internal_only, provider_only = process_reconciliation(internal_df, provider_df)

        categories = {
            'true_matches': true_matches,
            'mismatched_matches': mismatched_matches,
            'internal_only': internal_only,
            'provider_only': provider_only,
        }
        if category not in categories:
            return HttpResponse("Invalid category", status=400)

        response = HttpResponse(content_type='text/csv', headers={'Content-Disposition': f'attachment; filename="{category}.csv"'})
        categories[category].to_csv(response, index=False)
        return response
    except Exception as e:
        logger.error(f"Error exporting category: {str(e)}")
        return HttpResponse(str(e), status=500)


@login_required
def download_pdf(request, reconciliation_id: int):
    try:
        reconciliation = Reconciliation.objects.get(id=reconciliation_id, user=request.user)
        internal_df, provider_df = load_frames(reconciliation)

        true_matches, mismatched_matches, internal_only, provider_only = process_reconciliation(internal_df, provider_df)

        response = generate_pdf(true_matches, mismatched_matches, internal_only, provider_only)
        response['Content-Disposition'] = f'attachment; filename="reconciliation_{reconciliation_id}.pdf"'
        return response
    except Exception as e:
        logger.error(f"Error downloading PDF: {str(e)}")
        return HttpResponse(str(e), status=500)
