# Reconciliation Tool

I built this to compare the transactions in an internal system export against the statement a payment provider sends back. You upload both CSV files and it tells you where they agree and where they don't.

It is a small Django app. Pandas does the matching, Chart.js draws the summary chart, and Celery can re-run reconciliations on a schedule.

## How the matching works

Rows from the two files are paired up by transaction_reference. Every pair is then checked on amount, status, currency and customer_id. Each row ends up in one of four groups:

True matches are pairs where all four fields agree.
Mismatched matches are pairs where at least one field differs.
Internal only means the reference shows up in your file but not the provider's.
Provider only means the reverse.

Both files need these columns: transaction_reference, amount, status, date, currency, customer_id. A pair of small example files is in the sample_data folder.

## What you can do in the app

Log in, upload the two files, and the results page shows the four groups in tables with a bar chart on top. You can narrow things down by a date range, type in the filter box to search by transaction reference, export any group as a CSV, or download the whole thing as a PDF report. When uploading you can also pick daily or weekly if you want the reconciliation to run again automatically.

## Running it

You need Python 3.8 or newer. Redis is only needed if you want the scheduled runs.

```
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Then open http://127.0.0.1:8000/ and log in with the user you just created.

For scheduled runs, start Redis and then run these in two separate terminals:

```
celery -A Mini_Reconciliation_Tool worker -l info
celery -A Mini_Reconciliation_Tool beat -l info
```

Beat kicks things off at midnight every day. Weekly reconciliations only run on Mondays. On Windows add --pool=solo to the worker command.

## Tests

```
python manage.py test
```

## Project layout

Mini_Reconciliation_Tool holds the Django settings and Celery setup. The reconcile folder is the app itself: views.py has the matching logic and the PDF export, tasks.py has the scheduled jobs, and the templates are in reconcile/templates.

## Things to know

The secret key in settings.py is a development one and debug is on, so change both before putting this anywhere public. The database is SQLite and is not committed.
