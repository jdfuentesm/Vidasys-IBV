from django.urls import path

from config.urls import urlpatterns as institucionales

from .programacion import programar
from .reloj import control

urlpatterns = [path('capacitacion/tiempo/', control, name='demo_reloj'), path('capacitacion/programacion/', programar, name='demo_programacion'), *institucionales]
