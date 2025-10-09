from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages as django_messages
from django.conf import settings
from django.db.models import Q
from django.contrib.auth.views import LoginView
from django.contrib.auth import authenticate
from django.urls import reverse
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST
from django.utils import timezone

import requests
import random
import json
from django.core.mail import send_mail

# Forms & models
from .forms import (
    RegisterForm,
    ProfileForm,
    PostForm,
    CommentForm,
    MessageForm,
    PasswordResetRequestForm,
    OTPVerificationForm,
    SetNewPasswordForm,
)
from .models import (
    Profile,
    Post,
    Comment,
    Message,
    PasswordResetOTP,
)
from django.contrib.auth.models import User


# ---------- Utility / helpers ----------
def reverse_geocode(lat, lon):
    provider = getattr(settings, "LOCATION_PROVIDER", "nominatim")
    if provider == "nominatim":
        try:
            resp = requests.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"format": "jsonv2", "lat": lat, "lon": lon},
                headers={"User-Agent": "EagleFeed/1.0 (+https://example.com)"},
                timeout=5,
            )
            data = resp.json()
            return data.get("display_name", "")
        except Exception:
            return ""
    return ""


# ---------- Simple auth / root ----------
def root_redirect(request):
    if request.user.is_authenticated:
        return redirect("profile", username=request.user.username)
    return redirect("login")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("profile", username=request.user.username)
    view = LoginView.as_view(template_name="login.html")
    return view(request)


def logout_view(request):
    logout(request)
    return redirect("login")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("profile", username=request.user.username)
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("profile", username=user.username)
    else:
        form = RegisterForm()
    return render(request, "register.html", {"form": form})


# ---------- Profile / Posts ----------
@login_required
def profile_view(request, username):
    user_obj = get_object_or_404(User, username=username)
    posts = Post.objects.filter(author=user_obj).order_by("-created_at")

    target_profile = user_obj.profile
    following_profiles = target_profile.following.all()
    followers_profiles = target_profile.followers.all()

    is_owner = (request.user == user_obj)
    is_following = False
    if request.user.is_authenticated and not is_owner:
        is_following = request.user.profile.following.filter(pk=target_profile.pk).exists()

    context = {
        "user_obj": user_obj,
        "posts": posts,
        "following_profiles": following_profiles,
        "followers_profiles": followers_profiles,
        "is_owner": is_owner,
        "is_following": is_following,
    }
    return render(request, "profile.html", context)


@login_required
def edit_profile(request, username):
    if request.user.username != username:
        return redirect("profile", username=username)
    profile = request.user.profile
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            django_messages.success(request, "Profile updated.")
            return redirect("profile", username=username)
    else:
        form = ProfileForm(instance=profile)
    return render(request, "edit_profile.html", {"form": form})


@login_required
def add_post(request):
    """
    Accepts normal POST (redirect) and AJAX multipart POST (returns JSON).
    """
    if request.method == "POST":
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            # fill location via reverse geocode if lat/lon present
            if not getattr(post, "location_name", None) and getattr(post, "latitude", None) and getattr(post, "longitude", None):
                post.location_name = reverse_geocode(post.latitude, post.longitude)
            post.created_at = getattr(post, "created_at", timezone.now())
            post.save()
            # Ensure many-to-many (if any) saved
            form.save_m2m()

            # If AJAX request, return JSON so client can update feed without redirect
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                image_url = ""
                try:
                    if post.image:
                        image_url = request.build_absolute_uri(post.image.url)
                except Exception:
                    image_url = ""
                data = {
                    "success": True,
                    "post": {
                        "id": post.id,
                        "author_username": post.author.username,
                        "author_avatar": request.build_absolute_uri(post.author.profile.avatar.url) if getattr(getattr(post.author, 'profile', None), 'avatar', None) else "",
                        "created_at": post.created_at.strftime("%Y-%m-%d %H:%M"),
                        "caption": post.caption or "",
                        "image_url": image_url,
                        "location_name": post.location_name or "",
                        "likes_count": post.likes.count() if hasattr(post, "likes") else 0,
                        "comments_count": post.comments.count() if hasattr(post, "comments") else 0,
                    }
                }
                return JsonResponse(data)

            # normal POST fallback: redirect to profile
            return redirect("profile", username=request.user.username)
        else:
            # Invalid form: return errors for AJAX or render form for normal
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"success": False, "errors": form.errors}, status=400)
    else:
        form = PostForm()
    # For non-AJAX GET/POST fallback render the add_post template
    return render(request, "add_post.html", {"form": form})


@login_required
def edit_post(request, pk):
    post = get_object_or_404(Post, pk=pk)
    if post.author != request.user:
        return redirect("profile", username=request.user.username)
    if request.method == "POST":
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            post = form.save(commit=False)
            if not getattr(post, "location_name", None) and getattr(post, "latitude", None) and getattr(post, "longitude", None):
                post.location_name = reverse_geocode(post.latitude, post.longitude)
            post.save()
            return redirect("profile", username=request.user.username)
    else:
        form = PostForm(instance=post)
    return render(request, "edit_post.html", {"form": form, "post": post})


@login_required
def delete_post(request, pk):
    post = get_object_or_404(Post, pk=pk)
    if post.author == request.user:
        post.delete()
    return redirect("profile", username=request.user.username)


# ---------- Likes ----------
@login_required
def toggle_like(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    liked = False

    if request.user in post.likes.all():
        post.likes.remove(request.user)
    else:
        post.likes.add(request.user)
        liked = True

    if request.headers.get("x-requested-with") == "XMLHttpRequest" or request.method == "POST":
        return JsonResponse({
            "success": True,
            "liked": liked,
            "likes_count": post.likes.count(),
        })

    return redirect("home")


# ---------- Comments ----------
@login_required
@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    if request.method == "POST":
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.user = request.user
            comment.post = post
            comment.created_at = getattr(comment, "created_at", timezone.now())
            comment.save()
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({
                    "success": True,
                    "username": comment.user.username,
                    "text": comment.text if hasattr(comment, 'text') else getattr(comment, 'body', ''),
                    "created_at": comment.created_at.strftime("%Y-%m-%d %H:%M"),
                })
    # fallback: redirect back
    return redirect(request.META.get("HTTP_REFERER", "/"))


# ---------- Feed ----------
@login_required
def feed_view(request):
    profile = request.user.profile
    following_profiles = profile.following.all()
    followers_profiles = profile.followers.all()

    if following_profiles.exists():
        following_users = [p.user for p in following_profiles]
        posts = Post.objects.filter(author__in=following_users).order_by("-created_at")
    else:
        posts = Post.objects.exclude(author=request.user).order_by("?")[:50]

    comment_form = CommentForm()
    context = {
        "posts": posts,
        "comment_form": comment_form,
        "following_profiles": following_profiles,
        "followers_profiles": followers_profiles,
    }
    return render(request, "feed.html", context)


# ---------- Search ----------
@login_required
def search_view(request):
    q = request.GET.get("q", "")
    results = []
    if q:
        results = User.objects.filter(username__icontains=q).exclude(pk=request.user.pk)
    return render(request, "search.html", {"results": results, "q": q})


# ---------- Follow ----------
@login_required
def follow_toggle(request, username):
    target_user = get_object_or_404(User, username=username)
    profile = request.user.profile

    if target_user == request.user:
        return redirect("profile", username=username)

    if target_user.profile in profile.following.all():
        profile.following.remove(target_user.profile)
    else:
        profile.following.add(target_user.profile)

    return redirect("profile", username=username)


# ---------- Followers / Following ----------
@login_required
def followers_list(request, username):
    owner = get_object_or_404(User, username=username)
    followers_profiles = owner.profile.followers.all()
    return render(request, "follow_list.html", {
        "title": f"Followers of {owner.username}",
        "owner": owner,
        "profiles": followers_profiles,
    })


@login_required
def following_list(request, username):
    owner = get_object_or_404(User, username=username)
    following_profiles = owner.profile.following.all()
    return render(request, "follow_list.html", {
        "title": f"{owner.username} is following",
        "owner": owner,
        "profiles": following_profiles,
    })


# ---------- Messaging ----------
@login_required
def inbox_view(request):
    sent_to = Message.objects.filter(sender=request.user).values_list("recipient", flat=True)
    recv_from = Message.objects.filter(recipient=request.user).values_list("sender", flat=True)
    user_ids = set(list(sent_to) + list(recv_from))
    users = User.objects.filter(id__in=user_ids)
    return render(request, "inbox.html", {"users": users})


@login_required
def message_inbox(request):
    msgs = Message.objects.filter(Q(sender=request.user) | Q(recipient=request.user)).order_by('-created_at' if hasattr(Message, 'created_at') else '-timestamp')
    participants = []
    seen = set()
    for m in msgs:
        other = m.recipient if m.sender == request.user else m.sender
        if other.id not in seen:
            participants.append({
                "username": other.username,
                "display": other.username,
                "avatar": getattr(other.profile, "avatar.url", "") if hasattr(other, "profile") and getattr(other.profile, "avatar", None) else ""
            })
            seen.add(other.id)
    return render(request, "messages.html", {"participants": participants})


@login_required
def message_thread_api(request, username):
    try:
        other_user = User.objects.get(username=username)
    except User.DoesNotExist:
        return JsonResponse({"success": False, "error": "User not found"})

    messages = Message.objects.filter(
        (Q(sender=request.user) & Q(recipient=other_user)) |
        (Q(sender=other_user) & Q(recipient=request.user))
    ).order_by("created_at")

    data = []
    for m in messages:
        data.append({
            "id": m.id,
            "sender": m.sender.username,
            "body": m.body,
            "created_at": m.created_at.strftime("%Y-%m-%d %H:%M"),
        })

    return JsonResponse({"success": True, "messages": data})


@login_required
@require_POST
def send_message_ajax(request, username):
    other = get_object_or_404(User, username=username)
    body = request.POST.get("body") or (json.loads(request.body.decode()).get("body") if request.body else None)
    if not body:
        return JsonResponse({"success": False, "error": "Empty message"}, status=400)
    m = Message.objects.create(sender=request.user, recipient=other, body=body)
    ts = getattr(m, "created_at", None) or getattr(m, "timestamp", None)
    ts_str = ts.strftime("%Y-%m-%d %H:%M:%S") if ts else ""
    return JsonResponse({"success": True, "message": {
        "id": m.id,
        "sender": m.sender.username,
        "recipient": m.recipient.username,
        "body": m.body if hasattr(m, "body") else getattr(m, "text", ""),
        "created_at": ts_str
    }})


@login_required
def thread_view(request, username):
    other = get_object_or_404(User, username=username)
    if request.method == "POST":
        form = MessageForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.sender = request.user
            msg.recipient = other
            msg.save()
            return redirect("thread", username=username)
    else:
        form = MessageForm()
    created_field = "created_at" if hasattr(Message, "created_at") else "timestamp"
    conv = Message.objects.filter(Q(sender=request.user, recipient=other) | Q(sender=other, recipient=request.user)).order_by(created_field)
    Message.objects.filter(sender=other, recipient=request.user).update()
    return render(request, "thread.html", {"other": other, "conv": conv, "form": form})


# ---------- Password Reset ----------
def forgot_password_request(request):
    if request.method == "POST":
        form = PasswordResetRequestForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"]
            try:
                user = User.objects.get(email=email)
                otp = str(random.randint(100000, 999999))
                PasswordResetOTP.objects.create(user=user, otp=otp)
                send_mail(
                    "Your EagleFeed OTP",
                    f"Your password reset OTP is: {otp}",
                    getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@eaglefeed.com"),
                    [email],
                )
                request.session["reset_user_id"] = user.id
                return redirect("verify_otp")
            except User.DoesNotExist:
                django_messages.error(request, "No account found with that email.")
    else:
        form = PasswordResetRequestForm()
    return render(request, "forgot_password.html", {"form": form})


def verify_otp(request):
    user_id = request.session.get("reset_user_id")
    if not user_id:
        return redirect("forgot_password")
    user = User.objects.get(id=user_id)
    if request.method == "POST":
        form = OTPVerificationForm(request.POST)
        if form.is_valid():
            otp = form.cleaned_data["otp"]
            if PasswordResetOTP.objects.filter(user=user, otp=otp).exists():
                request.session["otp_verified"] = True
                return redirect("reset_password")
            else:
                django_messages.error(request, "Invalid OTP.")
    else:
        form = OTPVerificationForm()
    return render(request, "verify_otp.html", {"form": form})


def reset_password(request):
    user_id = request.session.get("reset_user_id")
    otp_verified = request.session.get("otp_verified")
    if not user_id or not otp_verified:
        return redirect("forgot_password")
    user = User.objects.get(id=user_id)
    if request.method == "POST":
        form = SetNewPasswordForm(request.POST)
        if form.is_valid():
            pw = form.cleaned_data["new_password"]
            user.set_password(pw)
            user.save()
            PasswordResetOTP.objects.filter(user=user).delete()
            request.session.flush()
            django_messages.success(request, "Password reset successful! You can now log in.")
            return redirect("login")
    else:
        form = SetNewPasswordForm()
    return render(request, "reset_password.html", {"form": form})


# ---------- Username Recovery ----------
def recover_username(request):
    if request.method == "POST":
        email = request.POST.get("email")
        try:
            user = User.objects.get(email=email)
            send_mail(
                subject="Your EagleFeed Username",
                message=f"Hi! Your EagleFeed username is: {user.username}",
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                recipient_list=[email],
                fail_silently=False,
            )
            return JsonResponse({"status": "success", "message": "Your username has been sent to your email."})
        except User.DoesNotExist:
            return JsonResponse({"status": "error", "message": "No account found with that email."})
    return JsonResponse({"status": "error", "message": "Invalid request."})
