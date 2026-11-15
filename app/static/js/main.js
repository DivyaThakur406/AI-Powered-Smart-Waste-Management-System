/**
 * ECO-SMART: Main Interactive JavaScript Utilities
 */

document.addEventListener("DOMContentLoaded", () => {
  // 1. Mobile Sidebar Toggle
  const sidebar = document.querySelector(".app-sidebar");
  const sidebarToggler = document.querySelector("#sidebarToggle");

  if (sidebarToggler && sidebar) {
    sidebarToggler.addEventListener("click", () => {
      sidebar.classList.toggle("show");
    });
  }

  // Close sidebar on clicking outside in mobile view
  document.addEventListener("click", (e) => {
    if (window.innerWidth < 992 && sidebar && sidebar.classList.contains("show")) {
      if (!sidebar.contains(e.target) && (!sidebarToggler || !sidebarToggler.contains(e.target))) {
        sidebar.classList.remove("show");
      }
    }
  });

  // 2. Drag & Drop File Upload Zones
  const dropzone = document.querySelector(".upload-dropzone");
  const fileInput = document.querySelector("#wasteImageInput");
  const previewBox = document.querySelector("#uploadPreviewBox");
  const previewImg = document.querySelector("#uploadPreviewImg");

  if (dropzone && fileInput) {
    ["dragenter", "dragover"].forEach(event => {
      dropzone.addEventListener(event, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach(event => {
      dropzone.addEventListener(event, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });

    dropzone.addEventListener("drop", (e) => {
      const files = e.dataTransfer.files;
      if (files.length > 0) {
        fileInput.files = files;
        showFilePreview(files[0]);
      }
    });

    dropzone.addEventListener("click", () => {
      fileInput.click();
    });

    fileInput.addEventListener("change", () => {
      if (fileInput.files.length > 0) {
        showFilePreview(fileInput.files[0]);
      }
    });
  }

  function showFilePreview(file) {
    if (!file || !file.type.startsWith("image/")) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      if (previewImg && previewBox) {
        previewImg.src = e.target.result;
        previewBox.classList.remove("d-none");
      }
    };
    reader.readAsDataURL(file);
  }

  // 3. Auto-dismiss alerts after 5 seconds
  const autoAlerts = document.querySelectorAll(".alert-dismissible");
  autoAlerts.forEach(alert => {
    setTimeout(() => {
      try {
        const bsAlert = new bootstrap.Alert(alert);
        bsAlert.close();
      } catch (err) {
        alert.remove();
      }
    }, 5000);
  });
});
