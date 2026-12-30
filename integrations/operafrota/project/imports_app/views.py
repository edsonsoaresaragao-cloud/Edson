from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render, redirect, get_object_or_404
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from .forms import UploadForm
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
