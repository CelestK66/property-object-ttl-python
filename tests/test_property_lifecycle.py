from src.property_lifecycle import PropertyObject, retention_for


def test_private_tenant_document_is_not_expired():
    item = PropertyObject("tenant_document", "property/tenant_document/lease.pdf", throwaway=False)

    assert retention_for(item) is None


def test_throwaway_inspection_reminder_gets_property_prefix_and_ttl():
    item = PropertyObject("inspection_reminder", "property/inspection_reminder/2026-10-24.json")

    assert retention_for(item, days=14).prefix == "property/inspection_reminder/"
    assert retention_for(item, days=14).days == 14
