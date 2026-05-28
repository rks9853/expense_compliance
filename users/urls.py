from django.urls import path

from users import views


urlpatterns = [
    path('roles/', views.list_roles, name='list_roles'),
    path('users/', views.users_collection, name='users_collection'),
    path('users/<uuid:user_id>/', views.user_detail, name='user_detail'),
]
