/* Своё фото-аватар: перед отправкой уменьшаем фото с телефона (часто 5–12 МБ) до 1024 px JPEG
   и поворачиваем по EXIF (createImageBitmap делает это сам). Если браузер не умеет открыть формат
   (например, HEIC) — отправляем как есть, сервер разберётся. */
(function () {
  "use strict";
  var MAX = 1024;
  function shrink(file) {
    if (!window.createImageBitmap || !window.DataTransfer) return Promise.resolve(null);
    return createImageBitmap(file, { imageOrientation: "from-image" }).then(function (bmp) {
      var k = Math.min(1, MAX / Math.max(bmp.width, bmp.height));
      var c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(bmp.width * k));
      c.height = Math.max(1, Math.round(bmp.height * k));
      c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
      return new Promise(function (res) { c.toBlob(res, "image/jpeg", 0.9); });
    }).catch(function () { return null; });
  }
  document.addEventListener("change", function (e) {
    var input = e.target;
    if (!input.matches || !input.matches("[data-avatar-input]") || !input.files || !input.files[0]) return;
    var form = input.form, btn = form && form.querySelector("button");
    if (btn) btn.disabled = true;
    shrink(input.files[0]).then(function (blob) {
      if (blob) {
        var dt = new DataTransfer();
        dt.items.add(new File([blob], "avatar.jpg", { type: "image/jpeg" }));
        input.files = dt.files;
      }
    }).finally(function () { if (btn) btn.disabled = false; });
  });
})();
