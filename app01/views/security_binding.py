import hashlib
import hmac
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError,transaction
from django.contrib.auth.hashers import check_password
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django import forms

from app01 import models
from app01.utils.permission import get_current_account
from app01.utils.redis_client import client

def _contact_code_key(account_id,email):
    # 邮箱不直接拼进 Redis key，避免特殊字符造成 key 混乱。
    email_hash=hashlib.sha256(email.encode("utf-8")).hexdigest()
    return f"contact-bind.email:{account_id}:{email_hash}"

# 验证接口限制尝试次数
@require_POST
def send_email_binding_code(req):
    account=get_current_account(req)
    if not account or not account.is_active:
        return JsonResponse({"success":False,"error":"请重新登录"},status=403)

    # 使用 Django 的邮件字段校验，不接受任意格式字符串。
    email=req.POST.get("email","").strip().lower()
    password=req.POST.get("password","")

    email_field=forms.EmailField()
    try:
        email=email_field.clean(email)
    except forms.ValidationError as exc:
        return JsonResponse({"success":False,"error":str(exc)},status=400)

    if not check_password(password,account.password):
        return JsonResponse({"success":False,"error":"当前密码错误"},status=400)

    key=_contact_code_key(account.pk,email)
    cooldown_key=f"{key}:cooldown"

    # 同一账号，同一邮箱每分钟最多发送一次
    # 429状态码，表示客户端在给定时间内发送过多请求，触发服务器速率限制
    if client.exists(cooldown_key):
        return JsonResponse({"success":False,"error":"请稍后再获取验证码"},status=429)

    # 返回六位随机整数作为验证码，不足前导补零,
    code=f"{secrets.randbelow(1_000_000):06d}"
    code_digest=hashlib.sha256(
        f"{account.pk}:{email}:{code}".encode("utf-8")
    ).hexdigest()

    #验证码仅在redis中短期保存摘要，不写入数据库
    client.set(key,code_digest,ex=600)
    client.set(cooldown_key,"1",ex=60)

    try:
        send_mail(
            subject="企业平台邮箱绑定验证码",
            message=f"你的验证码是{code},10分钟内有效",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    except Exception:
        client.delete(key)
        client.delete(cooldown_key)
        return JsonResponse(
            {"success":False,"error":"邮件发送失败,请稍后重试"},
            status=502
        )
    return JsonResponse({"success":True,"message":"验证码已发送"})