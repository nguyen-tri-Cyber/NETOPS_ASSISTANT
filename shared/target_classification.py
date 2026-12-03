"""Business taxonomy, deliberately independent of target_scope and probe protocol."""
from typing import Literal

TargetCategory = Literal['infrastructure', 'services']
TargetKind = Literal['router', 'switch', 'firewall', 'server', 'vm', 'network_device',
                     'website', 'api', 'database', 'dns', 'ssh', 'tls', 'other_service']

CATEGORY_LABELS = {'infrastructure':'Hạ tầng mạng', 'services':'Dịch vụ & Website'}
KIND_LABELS = {'router':'Router', 'switch':'Switch', 'firewall':'Firewall', 'server':'Máy chủ',
               'vm':'Máy ảo', 'network_device':'Hạ tầng khác', 'website':'Website', 'api':'API',
               'database':'Database', 'dns':'DNS', 'ssh':'SSH', 'tls':'TLS', 'other_service':'Dịch vụ khác'}
INFRASTRUCTURE_KINDS = {'router', 'switch', 'firewall', 'server', 'vm', 'network_device'}


def category_for_kind(kind):
    return 'infrastructure' if kind in INFRASTRUCTURE_KINDS else 'services'


def legacy_kind(service_type):
    return {'icmp':'network_device', 'http':'website', 'https':'website', 'dns':'dns', 'tls':'tls'}.get(service_type, 'other_service')


def default_kind(context):
    return legacy_kind(context.get_current_parameters().get('service_type'))


def default_category(context):
    params = context.get_current_parameters()
    return category_for_kind(params.get('target_kind') or legacy_kind(params.get('service_type')))
