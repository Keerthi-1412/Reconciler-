import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Mini_Reconciliation_Tool.settings')

application = get_wsgi_application()
