from django.urls import path

from config.urls import urlpatterns as institucionales

from .programacion import programar

urlpatterns = [path('capacitacion/programacion/', programar, name='demo_programacion'), *institucionales]
