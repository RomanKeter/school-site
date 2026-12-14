// Ссылки терминов и стрелка «назад» (ТЗ: стрелка в левом верхнем углу, видна при прокрутке,
// возвращает к заданию, с которого пришли).
(function () {
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a.term-link, a[data-solved-link]");
    if (a && !a.dataset.backSet) {
      var u = new URL(a.href, location.href);
      if (!u.searchParams.get("back")) {
        var back = document.body.dataset.backHere || (location.pathname + location.search);
        u.searchParams.set("back", back);
        a.href = u.pathname + u.search;
      }
      a.dataset.backSet = "1";
    }
    var b = e.target.closest && e.target.closest("[data-back-fixed]");
    if (b) {
      // Пришли по ссылке с этого же сайта — просто шаг назад: задание откроется там, где было.
      try {
        var ref = document.referrer ? new URL(document.referrer) : null;
        if (ref && ref.origin === location.origin && history.length > 1) {
          e.preventDefault();
          history.back();
        }
      } catch (_) {}
    }
  });
})();
