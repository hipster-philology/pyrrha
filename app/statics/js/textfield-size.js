/*
 * When TEXTFIELD_MAX_SIZE is configured, forms holding a larger text are not sent: the web server would
 * answer with an error page. Listens in the capture phase, before the handlers of forms sent by script.
 */
(function () {
  document.addEventListener('submit', function (event) {
    const limit = parseFloat(document.body.dataset.textfieldMax || '0');
    if (!limit) return;
    const tooLarge = Array.from(event.target.querySelectorAll('textarea'))
      .find(field => new Blob([field.value]).size > limit * 1024 * 1024);
    if (tooLarge) {
      event.preventDefault();
      event.stopImmediatePropagation();
      window.alert(document.body.dataset.textfieldMessage);
      tooLarge.focus();
    }
  }, true);
})();
