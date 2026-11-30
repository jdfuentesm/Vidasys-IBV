import os
bind = os.environ.get('BIND_ADDRESS', '0.0.0.0:' + os.environ.get('PORT', '8000'))
workers = int(os.environ.get('WEB_CONCURRENCY', '2'))
threads = 1
timeout = 60
max_requests = 1000
max_requests_jitter = 50
accesslog = '-'
errorlog = '-'
# No registrar IP, usuario, ruta, querystring, cabeceras ni cookies.
access_log_format = '%(m)s %(s)s %(L)s'
logconfig_dict = {
    'version': 1, 'disable_existing_loggers': False,
    'filters': {'sin_datos': {'()': 'core.seguridad.RegistroSeguro'}},
    'handlers': {'seguro': {'class': 'logging.StreamHandler', 'filters': ['sin_datos']}},
    'root': {'handlers': ['seguro'], 'level': 'INFO'},
    'loggers': {
        'gunicorn.error': {'handlers': ['seguro'], 'level': 'INFO', 'propagate': False},
        'gunicorn.access': {'handlers': ['seguro'], 'level': 'INFO', 'propagate': False},
    },
}
forwarded_allow_ips = os.environ.get('PROXY_ALLOWED_IPS', '127.0.0.1')
