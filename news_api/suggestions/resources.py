from import_export import resources
from .models import BlockedDomain

class BlockedDomainResource(resources.ModelResource):
    """
    Klasa Resource dla modelu BlockedDomain.
    """
    class Meta:
        model = BlockedDomain
        fields = ('id', 'domain', 'reason', 'blocked_at', 'blocked_by__username')
        export_order = fields
        # Ustawiamy 'blocked_by' na readonly, aby uniknąć problemów przy imporcie
        import_id_fields = ('domain',)
        skip_unchanged = True
        report_skipped = True