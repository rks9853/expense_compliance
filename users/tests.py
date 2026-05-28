from django.test import TestCase
from rest_framework.test import APIClient

from audit.models import AuditLog
from users.models import User, UserRole


class UserApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.controller = User.objects.create_user(
            username='controller',
            password='pass1234',
            role=UserRole.CONTROLLER
        )
        self.employee = User.objects.create_user(
            username='employee',
            password='pass1234',
            role=UserRole.EMPLOYEE
        )

    def test_roles_endpoint_is_public(self):
        response = self.client.get('/roles/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {role['value'] for role in response.data},
            {UserRole.EMPLOYEE, UserRole.REVIEWER, UserRole.CONTROLLER}
        )

    def test_controller_can_create_user_with_role(self):
        self.client.force_authenticate(self.controller)
        response = self.client.post('/users/', {
            'username': 'reviewer1',
            'email': 'reviewer1@example.com',
            'password': 'pass1234',
            'role': UserRole.REVIEWER
        }, format='json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['role'], UserRole.REVIEWER)
        self.assertTrue(
            AuditLog.objects.filter(action='USER_CREATED', actor=self.controller).exists()
        )

    def test_employee_cannot_create_user(self):
        self.client.force_authenticate(self.employee)
        response = self.client.post('/users/', {
            'username': 'notallowed',
            'password': 'pass1234',
            'role': UserRole.EMPLOYEE
        }, format='json')

        self.assertEqual(response.status_code, 403)

# Create your tests here.
