from django.urls import path
from . import views

urlpatterns = [
    # Autenticación
    path('auth/login/', views.login_view, name='login'),

    # Grupos de Investigación
    path('grupos/', views.GrupoListView.as_view(), name='grupos_list'),
    path('grupos/<int:grupo_id>/', views.GrupoDetailView.as_view(), name='grupos_detail'),
    path('grupos/<int:grupo_id>/members/', views.GrupoMembersView.as_view(), name='grupos_members'),
    path('grupos/<int:grupo_id>/members/<int:user_id>/', views.GrupoMemberDetailView.as_view(), name='grupos_member_detail'),
    path('grupos/<int:grupo_id>/invite/', views.GrupoInviteView.as_view(), name='grupos_invite'),

    # Aceptar invitación (AllowAny — viene del link del mail)
    path('invitations/<uuid:token>/accept/', views.AceptarInvitacionView.as_view(), name='invitacion_accept'),
]
