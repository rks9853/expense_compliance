from django.urls import path

from claims import views

urlpatterns = [
    path('health/', views.health, name='health'),
    path('login/', views.login, name='login'),
    path('claims/', views.claims_collection, name='claims_collection'),
    path('claims/<uuid:claim_id>/', views.claim_detail, name='claim_detail'),
    path('claims/<uuid:claim_id>/submit/', views.submit_claim, name='submit_claim'),
    path('claims/<uuid:claim_id>/review/', views.review_claim, name='review_claim'),
    path('claims/<uuid:claim_id>/comment/', views.add_comment, name='add_comment'),
    path('claims/<uuid:claim_id>/finalize/', views.finalize_claim, name='finalize_claim'),
    path('claims/<uuid:claim_id>/amend/', views.create_amendment, name='create_amendment'),
    path('claims/<uuid:claim_id>/amendments/', views.list_amendments, name='list_amendments'),
    path('claims/<uuid:claim_id>/evidence/', views.claim_evidence, name='claim_evidence'),
    path(
        'claims/<uuid:claim_id>/evidence/<uuid:evidence_id>/',
        views.evidence_detail,
        name='evidence_detail'
    ),
    path('evidence/<uuid:evidence_id>/reuse/', views.evidence_reuse, name='evidence_reuse'),
    path(
        'claims/<uuid:claim_id>/flag-evidence-reuse/',
        views.flag_evidence_reuse,
        name='flag_evidence_reuse'
    ),
    path('claims/<uuid:claim_id>/audit/', views.claim_audit, name='claim_audit'),
    path('claims/<uuid:claim_id>/history/', views.claim_history, name='claim_history'),
]
