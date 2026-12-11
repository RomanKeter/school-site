from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from django.core.cache import cache
from django.db import IntegrityError
from django.http import Http404

from . import devices
from .forms import ParentRegisterForm
from .models import ChildProfile, Family
from .services import create_parent
from .utils import get_child, get_parent, hidden_child_ids, set_trusted_device, trusted_family


def root(request):
    if get_child(request):
        return redirect("home")
    if get_parent(request):
        return redirect("parent_dashboard")
    return redirect("child_start")


def _client_ip(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR", "?"))


def _finish_child_login(request, child, remember=True, next_url="home"):
    """Сессия ребёнка: в приложении и при «Запомнить меня» — долгая (180 дней), иначе 8 часов."""
    login(request, child.user, backend="django.contrib.auth.backends.ModelBackend")
    long_s = getattr(settings, "CHILD_APP_SESSION_SECONDS", 180 * 24 * 3600)
    response = redirect(next_url)
    if devices.is_masya_app(request):
        request.session.set_expiry(long_s)
        devices.issue_device(request, response, child)
    elif remember:
        request.session.set_expiry(long_s)
    else:
        request.session.set_expiry(getattr(settings, "CHILD_SESSION_SECONDS", 8 * 3600))
    return response


def child_start(request):
    """Э1 (D-1200): вход ребёнка без родителя — логин (или привязанная почта/телефон) и пароль.
    Работает на любом устройстве. Никаких списков детей: каждый видит только своё пространство."""
    from .identity import authenticate_child

    if get_child(request):
        return redirect("home")
    error, ident = None, ""
    if request.method == "POST":
        ident = (request.POST.get("login") or "").strip()[:254]
        child, err = authenticate_child(request, ident, request.POST.get("password") or "")
        if child is not None:
            return _finish_child_login(request, child, remember=bool(request.POST.get("remember")))
        error = err[0]
        return render(request, "accounts/child_login.html", {"error": error, "ident": ident},
                      status=429 if err[1] == 429 else 200)
    return render(request, "accounts/child_login.html", {"error": error, "ident": ident})


def child_pin(request, child_id):
    """Старый адрес входа по аватарке и PIN: теперь вход общий — логин и пароль (PIN подходит как пароль)."""
    return redirect("child_start")


def child_register(request):
    """Самостоятельная регистрация ребёнка: имя, логин, пароль, аватар по желанию. Почта не нужна."""
    from .forms import ChildRegisterForm
    from .services import register_child

    if get_child(request):
        return redirect("home")
    if getattr(settings, "REGISTRATION_OPEN", True) is False:
        raise Http404
    form = ChildRegisterForm(request.POST or None)
    if request.method == "POST":
        ip_key = f"reg:{_client_ip(request)}"
        n = cache.get(ip_key, 0)
        if n >= 10:
            form.add_error(None, "Слишком много регистраций с этого устройства. Попробуй позже.")
        elif form.is_valid():
            cd = form.cleaned_data
            try:
                child = register_child(cd["login"], cd["password1"], cd["display_name"], cd.get("avatar_code") or "fox")
            except IntegrityError:
                form.add_error("login", "Такой логин уже занят. Придумай другой.")
            else:
                cache.set(ip_key, n + 1, 3600)
                messages.success(request, f"Ура, аккаунт готов! Твой логин: {child.user.username}. Запомни его и пароль.")
                return _finish_child_login(request, child, remember=True)
    from .models import AVATARS
    return render(request, "accounts/child_register.html", {"form": form, "avatars": AVATARS,
                                                            "picked": (form.data.get("avatar_code") if form.is_bound else "") or "fox"})


def parent_register(request):
    """Регистрация родителя больше не нужна: ребёнок регистрируется сам (D-1200)."""
    return redirect("child_register")


class ParentLoginView(LoginView):
    template_name = "accounts/parent_login.html"

    def form_valid(self, form):
        user = form.get_user()
        if user.role == "child":
            form.add_error(None, "Это вход для взрослых.")
            return self.form_invalid(form)
        response = super().form_valid(form)
        if not self.request.POST.get("remember"):
            self.request.session.set_expiry(0)
        if hasattr(user, "parent_profile"):
            set_trusted_device(response, user.parent_profile.family)  # устройство становится семейным
        return response

    def get_success_url(self):
        return self.get_redirect_url() or "/parent/"


@require_POST
def do_logout(request):
    was_child = get_child(request) is not None
    response = redirect("child_start")
    devices.revoke_cookie(request, response)
    logout(request)
    if not was_child:
        messages.info(request, "Вы вышли из кабинета.")
    return response


# --- Восстановление доступа родителя: «Забыл пароль / имя» -----------------------------

from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.tokens import default_token_generator  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.core.mail import send_mail  # noqa: E402
from django.urls import reverse  # noqa: E402
from django.utils.encoding import force_bytes  # noqa: E402
from django.utils.http import urlsafe_base64_encode  # noqa: E402

from .forms import ForgotForm  # noqa: E402

FORGOT_MAX_PER_HOUR_IP = 10
FORGOT_MAX_PER_HOUR_EMAIL = 3
NEUTRAL_MSG = "Если такой адрес есть у нас, мы отправили на него письмо с логином и ссылкой для нового пароля."


def _rate_ok(key, limit, seconds=3600):
    n = cache.get(key, 0)
    if n >= limit:
        return False
    cache.set(key, n + 1, seconds)
    return True


def _client_ip(request):
    return (request.META.get("REMOTE_ADDR") or "?")


def send_access_mail(request, email: str) -> None:
    """«Забыл логин или пароль»: на почту родителя уходит логин и ссылка для нового пароля.
    Ответ пользователю всегда нейтральный (не раскрываем, есть ли такая почта). Используется сайтом и приложением."""
    email = (email or "").strip().lower()
    if not email or not (_rate_ok(f"forgot:ip:{_client_ip(request)}", FORGOT_MAX_PER_HOUR_IP)
                         and _rate_ok(f"forgot:em:{email}", FORGOT_MAX_PER_HOUR_EMAIL)):
        return
    User = get_user_model()
    users = User.objects.filter(email__iexact=email, is_active=True, parent_profile__isnull=False).exclude(role="child")
    for u in users:
        if not u.has_usable_password():
            continue
        uid = urlsafe_base64_encode(force_bytes(u.pk))
        token = default_token_generator.make_token(u)
        link = request.build_absolute_uri(reverse("password_reset_confirm", args=[uid, token]))
        body = (
            f"Здравствуйте!\n\nВаш логин для входа в кабинет родителя: {u.username}\n\n"
            f"Чтобы задать новый пароль, откройте ссылку (она действует {settings.PASSWORD_RESET_TIMEOUT // 3600} ч.):\n{link}\n\n"
            "Сам пароль мы прислать не можем: он хранится в зашифрованном виде.\n"
            "Если вы ничего не просили — просто проигнорируйте это письмо."
        )
        try:
            send_mail("Учимся с Масей: доступ к кабинету", body, None, [email], fail_silently=False)
        except Exception:  # почта не настроена/недоступна: ответ всё равно нейтральный
            import logging
            logging.getLogger(__name__).exception("forgot-password mail failed")


FORGOT_MSG = ("Письма и SMS сайт пока отправлять не умеет, поэтому восстановить пароль автоматически нельзя. "
              "Попроси взрослого написать администратору сайта: он проверит, что аккаунт твой, и поможет задать новый пароль.")


def forgot_password(request):
    """«Забыл пароль» (D-1200): честно — восстановление через администратора, никаких «письмо отправлено»."""
    return render(request, "accounts/forgot.html", {"msg": FORGOT_MSG})


def reset_confirm(request, uidb64, token):
    from django.contrib.auth.forms import SetPasswordForm
    from django.utils.http import urlsafe_base64_decode

    User = get_user_model()
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        user = None
    if user is None or user.role == "child" or not default_token_generator.check_token(user, token):
        return render(request, "accounts/reset_invalid.html", status=400)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Пароль изменён. Войдите с новым паролем.")
        return redirect("parent_login")
    return render(request, "accounts/reset_confirm.html", {"form": form, "login_name": user.username})
