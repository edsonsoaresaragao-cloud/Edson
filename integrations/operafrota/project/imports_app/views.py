from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render, redirect, get_object_or_404
from .forms import UploadForm
from .models import ImportJob
from .services import preview, confirm


def admin_only(u):
    return u.is_authenticated and u.is_superuser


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
        data = preview(job, form.cleaned_data["sheet"])
        request.session[f"import_sheet_{job.pk}"] = form.cleaned_data["sheet"]
        return render(request, "imports_app/preview.html", {"job": job, "data": data})
    return render(request, "imports_app/upload.html", {"form": form})


@user_passes_test(admin_only)
def confirm_import(request, pk):
    job = get_object_or_404(ImportJob, pk=pk, user=request.user, state="preview")
    if request.method == "POST":
        result = confirm(
            job, request.session.get(f"import_sheet_{pk}", ""), request.user
        )
        messages.success(
            request,
            f"Importados: {result['imported']}; ignorados: {result['ignored']}.",
        )
        return redirect("vehicles:list")
    return redirect("imports_app:upload")
