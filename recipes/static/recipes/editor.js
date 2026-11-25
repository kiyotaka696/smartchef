// SmartChef recipe editor: waiting state only. The server does all checks.
(function () {
  "use strict";

  var form = document.getElementById("edit-form");
  var button = document.getElementById("edit-submit");
  var waiting = document.getElementById("edit-waiting");
  if (!form || !button) {
    return;
  }

  form.addEventListener("submit", function (event) {
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    // Disable after the submit has started so the form still sends normally.
    window.setTimeout(function () {
      button.disabled = true;
      button.textContent = button.getAttribute("data-wait");
      if (waiting) {
        waiting.hidden = false;
      }
    }, 0);
  });

  // Coming back with the browser "Back" button must not leave the button disabled.
  window.addEventListener("pageshow", function () {
    button.disabled = false;
  });
})();
