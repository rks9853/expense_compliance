from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from audit.models import AuditLog
from claims.models import Claim, ClaimStatus
from users.models import User, UserRole


class ComplianceWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee = User.objects.create_user(
            username='employee',
            email='employee@example.com',
            password='pass',
            role=UserRole.EMPLOYEE
        )
        self.reviewer = User.objects.create_user(
            username='reviewer',
            email='reviewer@example.com',
            password='pass',
            role=UserRole.REVIEWER
        )
        self.controller = User.objects.create_user(
            username='controller',
            email='controller@example.com',
            password='pass',
            role=UserRole.CONTROLLER
        )

    def test_claim_lifecycle_with_audit_entries(self):
        self.client.force_authenticate(self.employee)
        create_response = self.client.post('/claims/', {
            'amount': '150.00',
            'description': 'Client travel',
            'purpose': 'travel reimbursement'
        }, format='json')
        self.assertEqual(create_response.status_code, 201)
        claim_id = create_response.data['id']

        submit_without_evidence = self.client.post(f'/claims/{claim_id}/submit/')
        self.assertEqual(submit_without_evidence.status_code, 409)

        receipt = SimpleUploadedFile(
            'travel_receipt.pdf',
            b'%PDF-1.4 receipt',
            content_type='application/pdf'
        )
        evidence_response = self.client.post(
            f'/claims/{claim_id}/evidence/',
            {'file': receipt},
            format='multipart'
        )
        self.assertEqual(evidence_response.status_code, 201)

        submit_response = self.client.post(f'/claims/{claim_id}/submit/')
        self.assertEqual(submit_response.status_code, 201)

        self.client.force_authenticate(self.reviewer)
        review_response = self.client.post(f'/claims/{claim_id}/review/', {
            'decision': ClaimStatus.APPROVED,
            'remarks': 'Evidence is sufficient.'
        }, format='json')
        self.assertEqual(review_response.status_code, 200)

        self.client.force_authenticate(self.controller)
        finalize_response = self.client.post(f'/claims/{claim_id}/finalize/')
        self.assertEqual(finalize_response.status_code, 200)

        claim = Claim.objects.get(id=claim_id)
        self.assertEqual(claim.status, ClaimStatus.FINALIZED)
        self.assertTrue(AuditLog.objects.filter(claim=claim, action='CLAIM_FINALIZED').exists())

    def test_audit_logs_are_append_only(self):
        claim = Claim.objects.create(
            employee=self.employee,
            amount='10.00',
            description='Taxi',
            purpose='travel'
        )
        log = AuditLog.objects.create(
            claim=claim,
            actor=self.employee,
            action='CLAIM_CREATED',
            new_value={'status': ClaimStatus.DRAFT}
        )

        log.action = 'TAMPERED'
        with self.assertRaises(RuntimeError):
            log.save()

        with self.assertRaises(RuntimeError):
            log.delete()

# Create your tests here.
