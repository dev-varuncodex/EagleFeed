from django.urls import path
from . import views

urlpatterns = [
    # Root and authentication
    path("", views.root_redirect, name="root"),
    path("home/", views.feed_view, name="home"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # Profile
    path("profile/<str:username>/", views.profile_view, name="profile"),
    path("profile/<str:username>/edit/", views.edit_profile, name="edit_profile"),

    # Posts
    path("post/add/", views.add_post, name="add_post"),
    path("post/<int:pk>/edit/", views.edit_post, name="edit_post"),
    path("post/<int:pk>/delete/", views.delete_post, name="delete_post"),
    path("post/<int:post_id>/like/", views.toggle_like, name="toggle_like"),
    path("post/<int:post_id>/comment/", views.add_comment, name="add_comment"),

    # Search and Follow
    path("search/", views.search_view, name="search"),
    path("follow/<str:username>/", views.follow_toggle, name="follow_toggle"),
    path("followers/<str:username>/", views.followers_list, name="followers_list"),
    path("following/<str:username>/", views.following_list, name="following_list"),

    # Messages (💬 new Messenger-style layout)
    path("messages/", views.message_inbox, name="messages"),  # <-- new unified page
    path("messages/thread/<str:username>/", views.message_thread_api, name="message_thread_api"),
    path("messages/send/<str:username>/", views.send_message_ajax, name="send_message_ajax"),


    # Legacy routes (optional, safe to keep)
    path("inbox/", views.inbox_view, name="inbox"),
    path("thread/<str:username>/", views.thread_view, name="thread"),

    # Password & Username recovery
    path("forgot_password/", views.forgot_password_request, name="forgot_password"),
    path("verify_otp/", views.verify_otp, name="verify_otp"),
    path("reset_password/", views.reset_password, name="reset_password"),
    path("recover-username/", views.recover_username, name="recover_username"),
]
