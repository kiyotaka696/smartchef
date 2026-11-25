// SmartChef cooking mode: one step at a time. State lives only in this page,
// so another recipe or a page reload always starts from step 1.
(function () {
  "use strict";

  var dataElement = document.getElementById("cooking-data");
  if (!dataElement) {
    return;
  }
  var data = JSON.parse(dataElement.textContent);
  var steps = Array.isArray(data.steps) ? data.steps : [];
  var ru = data.language === "ru";
  if (!steps.length) {
    return;
  }

  var stepView = document.getElementById("cooking-step-view");
  var finishView = document.getElementById("cooking-finish");
  var label = document.getElementById("cooking-step-label");
  var text = document.getElementById("cooking-step-text");
  var position = document.getElementById("cooking-position");
  var doneLabel = document.getElementById("cooking-done");
  var bar = document.getElementById("cooking-bar");
  var backButton = document.getElementById("cooking-back");
  var confirmButton = document.getElementById("cooking-confirm");
  var restartButton = document.getElementById("cooking-restart");
  var finishTitle = document.getElementById("cooking-finish-title");

  var current = 0;          // index of the open step
  var done = {};            // completed step indexes (a set)
  var finished = false;
  var locked = false;       // ignores a fast double click on "confirm"

  function doneCount() {
    return Object.keys(done).length;
  }

  function render(moveFocus) {
    var total = steps.length;
    stepView.hidden = finished;
    finishView.hidden = !finished;

    position.textContent = (ru ? "Шаг " : "Қадам ") + (Math.min(current, total - 1) + 1) + "/" + total;
    doneLabel.textContent = (ru ? "Выполнено " : "Орындалды ") + doneCount() + "/" + total;
    bar.style.width = Math.round((doneCount() / total) * 100) + "%";

    if (finished) {
      if (moveFocus) {
        finishTitle.focus();
      }
      return;
    }

    label.textContent = (ru ? "Шаг " : "Қадам ") + (current + 1);
    text.textContent = steps[current];
    backButton.disabled = current === 0;
    confirmButton.textContent = current === total - 1
      ? (ru ? "✓ Готово, завершить" : "✓ Орындадым, аяқтау")
      : (ru ? "✓ Готово, дальше" : "✓ Орындадым");
    if (moveFocus) {
      label.focus();
    }
  }

  backButton.addEventListener("click", function () {
    if (current > 0 && !finished) {
      current -= 1;
      render(true);
    }
  });

  confirmButton.addEventListener("click", function () {
    if (locked || finished) {
      return;
    }
    locked = true;
    window.setTimeout(function () { locked = false; }, 400);

    done[current] = true;
    if (current === steps.length - 1) {
      finished = true;
    } else {
      current += 1;
    }
    render(true);
  });

  restartButton.addEventListener("click", function () {
    current = 0;
    done = {};
    finished = false;
    render(true);
  });

  render(false);
})();
