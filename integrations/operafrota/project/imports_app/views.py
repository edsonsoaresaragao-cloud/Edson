from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import render, redirect, get_object_or_404
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.http import require_http_methods
from .forms import InvalidateImportsForm, UploadForm
from .invalidation import invalidate_imports
from .models import ImportJob
from .services import preview, confirm
from accounts.roles import is_operafrota_admin as admin_only


@user_passes_test(admin_only)
def upload(request):
    form = UploadForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        job = ImportJob.objects.create(
            user=request.user,
            original_name=form.cleaned_data["file"].name,
            stored_file=form.cleaned_data["file"],
            segment=form.cleaned_data["segment"],
        )
        data = preview(job)
        request.session[f"import_sheet_{job.pk}"] = data["sheet"]
        return render(request, "imports_app/preview.html", {"job": job, "data": data})
    return render(request, "imports_app/upload.html", {"form": form})


@user_passes_test(admin_only)
def confirm_import(request, pk):
    job = get_object_or_404(ImportJob, pk=pk, user=request.user, state="preview")
    if request.method == "POST":
        try:
            result = confirm(
                job, request.session.get(f"import_sheet_{pk}", ""), request.user
            )
        except (ValueError, IntegrityError, ValidationError) as error:
            messages.error(
                request,
                (
                    (
                        " ".join(error.messages)
                        if isinstance(error, ValidationError)
                        else str(error)
                    )
                    if isinstance(error, (ValueError, ValidationError))
                    else "Não foi possível confirmar a importação. Nenhuma alteração foi aplicada. Tente novamente."
                ),
            )
            return redirect("imports_app:upload")
        messages.success(
            request,
            f"Importados: {result['imported']}; ignorados: {result['ignored']}. "
            f"Base única — novos CNPJs cadastrados: {result.get('suppliers_created', 0)}; "
            f"cadastros complementados: {result.get('suppliers_completed', 0)}.",
        )
        if result.get("invalid_supplier_tax"):
            messages.warning(
                request,
                f"{result['invalid_supplier_tax']} linhas com CNPJ inválido: os fornecedores dessas linhas não foram cadastrados.",
            )
        return redirect("vehicles:list")
    return redirect("imports_app:upload")


@user_passes_test(admin_only)
@require_http_methods(["GET", "POST"])
def history(request):
    form = InvalidateImportsForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            result = invalidate_imports(
                form.cleaned_data["jobs"].values_list("pk", flat=True),
                actor=request.user,
                reason=form.cleaned_data["reason"],
            )
        except ValueError as error:
            form.add_error(None, str(error))
        else:
            messages.success(
                request,
                f"{result['invalidated']} importações desconsideradas. "
                "Confirme os arquivos corretos em Importar planilha para atualizar a base.",
            )
            if result["unavailable_bases"]:
                messages.warning(
                    request,
                    "Algumas bases válidas não puderam ser recuperadas do arquivo original. "
                    "Os dados desconsiderados foram removidos das contagens; confirme uma nova planilha válida.",
                )
            return redirect("imports_app:history")
    query = request.GET.get("q", "").strip()[:255]
    jobs = ImportJob.objects.select_related("user", "invalidated_by").order_by(
        "-created_at", "-pk"
    )
    if query:
        jobs = jobs.filter(
            Q(original_name__icontains=query)
            | Q(
                pk=(
                    int(query)
                    if query.isascii() and query.isdigit() and len(query) < 19
                    else -1
                )
            )
        )
    return render(
        request,
        "imports_app/history.html",
        {
            "page": Paginator(jobs, 25).get_page(request.GET.get("page")),
            "query": query,
            "form": form,
            "selected_jobs": set(request.POST.getlist("jobs")),
        },
    )
