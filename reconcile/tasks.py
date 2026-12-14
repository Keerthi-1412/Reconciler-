from datetime import datetime

from celery import shared_task

from .models import Reconciliation
from .views import load_frames, process_reconciliation


@shared_task
def run_reconciliation(reconciliation_id: int):
    try:
        reconciliation = Reconciliation.objects.get(id=reconciliation_id)
        internal_df, provider_df = load_frames(reconciliation)
        process_reconciliation(internal_df, provider_df)

        reconciliation.last_reconciled = datetime.now()
        reconciliation.save()
    except Exception as e:
        print(f"Error running reconciliation: {str(e)}")


@shared_task
def schedule_reconciliations():
    try:
        for reconciliation in Reconciliation.objects.filter(schedule_frequency__in=['daily', 'weekly']):
            # Weekly ones only run on Mondays
            if reconciliation.schedule_frequency == 'daily' or datetime.now().weekday() == 0:
                run_reconciliation.delay(reconciliation.id)
    except Exception as e:
        print(f"Error scheduling reconciliations: {str(e)}")
