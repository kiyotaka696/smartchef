// SmartChef: browser-only filtering and selection. No API calls here.
(function () {
  "use strict";

  var dataElement = document.getElementById("product-catalog-data");
  if (!dataElement) {
    return;
  }
  var catalog = JSON.parse(dataElement.textContent);
  var language = catalog.language === "ru" ? "ru" : "kk";

  var byId = {};
  catalog.products.forEach(function (product) {
    byId[product.id] = product;
  });

  var search = document.getElementById("catalog-search");
  var selectedBox = document.getElementById("catalog-selected");
  var counter = document.getElementById("catalog-count");
  var clearButton = document.getElementById("catalog-clear");
  var noneHint = document.getElementById("catalog-none");
  var emptyHint = document.getElementById("catalog-empty");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".product-card[data-product-id]"));
  var filterButtons = Array.prototype.slice.call(document.querySelectorAll(".filters [data-category]"));
  var activeCategory = "all";

  function checkboxFor(card) {
    return card.querySelector('input[name="selected_products"]');
  }

  function findCheckbox(productId) {
    for (var i = 0; i < cards.length; i++) {
      if (cards[i].getAttribute("data-product-id") === productId) {
        return checkboxFor(cards[i]);
      }
    }
    return null;
  }

  function applyFilter() {
    var query = (search ? search.value : "").trim().toLowerCase();
    var visible = 0;
    cards.forEach(function (card) {
      var product = byId[card.getAttribute("data-product-id")];
      var inCategory = activeCategory === "all" || card.getAttribute("data-category") === activeCategory;
      var names = product ? (product.kk + " " + product.ru).toLowerCase() : "";
      var matches = !query || names.indexOf(query) !== -1;
      var show = inCategory && matches;
      card.hidden = !show;
      if (show) {
        visible += 1;
      }
    });
    if (emptyHint) {
      emptyHint.hidden = visible !== 0;
    }
  }

  function renderSelected() {
    var selectedIds = cards
      .filter(function (card) { return checkboxFor(card).checked; })
      .map(function (card) { return card.getAttribute("data-product-id"); });

    while (selectedBox.firstChild) {
      selectedBox.removeChild(selectedBox.firstChild);
    }

    selectedIds.forEach(function (productId) {
      var product = byId[productId];
      var name = product ? product[language] : productId;

      var tag = document.createElement("span");
      tag.className = "tag";
      var label = document.createElement("span");
      label.textContent = name;
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "tag-remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", (language === "ru" ? "Убрать: " : "Алып тастау: ") + name);
      remove.addEventListener("click", function () {
        var box = findCheckbox(productId);
        if (box) {
          box.checked = false;
        }
        renderSelected();
      });
      tag.appendChild(label);
      tag.appendChild(remove);
      selectedBox.appendChild(tag);
    });

    counter.textContent = String(selectedIds.length);
    if (noneHint) {
      noneHint.hidden = selectedIds.length !== 0;
    }
    cards.forEach(function (card) {
      card.classList.toggle("is-selected", checkboxFor(card).checked);
    });
  }

  filterButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      activeCategory = button.getAttribute("data-category");
      filterButtons.forEach(function (other) {
        other.setAttribute("aria-pressed", other === button ? "true" : "false");
      });
      applyFilter();
    });
  });

  if (search) {
    search.addEventListener("input", applyFilter);
    search.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
      }
    });
  }

  cards.forEach(function (card) {
    checkboxFor(card).addEventListener("change", renderSelected);
  });

  if (clearButton) {
    clearButton.addEventListener("click", function () {
      cards.forEach(function (card) {
        checkboxFor(card).checked = false;
      });
      renderSelected();
    });
  }

  applyFilter();
  renderSelected();
})();
