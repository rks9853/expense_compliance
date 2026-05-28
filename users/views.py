from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from audit.models import AuditLog
from users.models import User, UserRole
from users.serializers import RoleSerializer, UserCreateSerializer, UserSerializer


ROLE_DESCRIPTIONS = {
    UserRole.EMPLOYEE: 'Company staff member',
    UserRole.REVIEWER: 'Finance verification team',
    UserRole.CONTROLLER: 'Finance admin/compliance officer',
}


def _is_controller(user):
    return user.is_authenticated and user.role == UserRole.CONTROLLER


def _role_payload():
    return [
        {
            'value': value,
            'label': label,
            'real_world_equivalent': ROLE_DESCRIPTIONS[value],
        }
        for value, label in UserRole.choices
    ]


@extend_schema(
    summary='List supported user roles',
    responses={200: RoleSerializer(many=True)},
    auth=[],
)
@api_view(['GET'])
@permission_classes([AllowAny])
def list_roles(request):
    return Response(_role_payload())


@extend_schema(
    methods=['GET'],
    summary='List users',
    parameters=[
        OpenApiParameter(
            name='role',
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            description='Optional role filter: EMPLOYEE, REVIEWER, or CONTROLLER.'
        )
    ],
    responses={200: UserSerializer(many=True), 403: OpenApiTypes.OBJECT},
)
@extend_schema(
    methods=['POST'],
    summary='Create a user with a compliance role',
    request=UserCreateSerializer,
    responses={201: UserSerializer, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def users_collection(request):
    if not _is_controller(request.user):
        return Response(
            {'error': 'Only Finance Controllers can manage users.'},
            status=status.HTTP_403_FORBIDDEN
        )

    if request.method == 'GET':
        queryset = User.objects.all().order_by('username')
        role = request.query_params.get('role')
        if role:
            queryset = queryset.filter(role=role)
        return Response(UserSerializer(queryset, many=True).data)

    serializer = UserCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    user = serializer.save()
    AuditLog.objects.create(
        claim=None,
        actor=request.user,
        action='USER_CREATED',
        old_value=None,
        new_value={
            'user_id': str(user.id),
            'username': user.username,
            'email': user.email,
            'role': user.role,
            'real_world_equivalent': ROLE_DESCRIPTIONS[user.role],
        }
    )
    return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary='Retrieve a user',
    responses={200: UserSerializer, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_detail(request, user_id):
    if not _is_controller(request.user) and str(request.user.id) != str(user_id):
        return Response(
            {'error': 'You can only view your own user record unless you are a Finance Controller.'},
            status=status.HTTP_403_FORBIDDEN
        )

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

    return Response(UserSerializer(user).data)
