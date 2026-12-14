import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Mini_Reconciliation_Tool.settings')

application = get_asgi_application()
