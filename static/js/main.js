/*
  main.js - Presentation tier behavior for Football Tendencies (vanilla JavaScript).

  What this file does:
  1. Mobile navigation (open/close the sidebar)
  2. Game switcher in the top bar
  3. Client side validation for the game, play and weather forms
  4. Show/hide the pass completion field based on Run or Pass
  5. Delete confirmation dialogs
  6. Prevent double submits and show loading indicators
  7. Auto apply tendency filters

  Important: this file never calls an outside API. The weather service
  (Open-Meteo) is called by Flask on the server. The server also
  re-validates everything, because browser checks can be bypassed.
*/

document.addEventListener("DOMContentLoaded", function () {
  setupMobileNav();
  setupGameSwitcher();
  setupFlashMessages();
  setupConfirmDialogs();
  setupPlayForm();
  setupFormValidation();
  setupLoadingForms();
  setupAutoFilters();
  setupPrintButton();
});

/* ---------------------------------------------------------------- 1. mobile nav */
function setupMobileNav() {
  const toggle = document.getElementById("menu-toggle");
  const backdrop = document.getElementById("nav-backdrop");
  if (!toggle) return;

  function setOpen(isOpen) {
    document.body.classList.toggle("nav-open", isOpen);
    toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
  }
  toggle.addEventListener("click", function () {
    setOpen(!document.body.classList.contains("nav-open"));
  });
  backdrop.addEventListener("click", function () { setOpen(false); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") setOpen(false);
  });
}

/* ---------------------------------------------------------------- 2. game switcher */
function setupGameSwitcher() {
  const select = document.querySelector("[data-game-select]");
  if (!select) return;
  select.addEventListener("change", function () {
    // Build the form action for the chosen game (e.g. /games/select/3) and submit it.
    const form = select.closest("form");
    form.action = select.dataset.urlTemplate.replace(/0$/, select.value);
    form.submit();
  });
}

/* ---------------------------------------------------------------- flash messages */
function setupFlashMessages() {
  document.querySelectorAll(".flash-close").forEach(function (button) {
    button.addEventListener("click", function () { button.parentElement.remove(); });
  });
  // Success messages fade away on their own after a few seconds.
  document.querySelectorAll(".flash-stack .flash-success").forEach(function (flash) {
    setTimeout(function () { flash.remove(); }, 4000);
  });
}

/* ---------------------------------------------------------------- 5. delete confirmation */
function setupConfirmDialogs() {
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm)) {
        event.preventDefault();
      }
    });
  });
}

/* ---------------------------------------------------------------- 4. play form behavior */
function setupPlayForm() {
  const form = document.querySelector("form[data-validate='play']");
  if (!form) return;

  const completionField = form.querySelector("[data-completion-field]");
  const completionInputs = completionField.querySelectorAll("input");

  // Show "Pass Result" only for passes. Disabled inputs are not sent to the server.
  function updateCompletion() {
    const type = form.querySelector("input[name='play_type']:checked");
    const isPass = type && type.value === "Pass";
    completionField.hidden = !isPass;
    completionInputs.forEach(function (input) {
      input.disabled = !isPass;
      if (!isPass) input.checked = false;
    });
  }
  form.querySelectorAll("input[name='play_type']").forEach(function (radio) {
    radio.addEventListener("change", updateCompletion);
  });
  updateCompletion();

  // + and - buttons next to the yards box for quick entry on a phone.
  const yards = form.querySelector("#yards");
  form.querySelectorAll("[data-step]").forEach(function (button) {
    button.addEventListener("click", function () {
      const current = parseInt(yards.value || "0", 10);
      const next = Math.max(-99, Math.min(99, current + parseInt(button.dataset.step, 10)));
      yards.value = next;
    });
  });

  // Show a friendly label for the yard line as the coach types (-25 = "Own 25").
  const yardLine = form.querySelector("#yard_line");
  const hint = form.querySelector("[data-yard-hint]");
  const defaultHint = hint.textContent;
  yardLine.addEventListener("input", function () {
    const value = parseInt(yardLine.value, 10);
    if (isNaN(value)) { hint.textContent = defaultHint; }
    else if (value === 0) { hint.textContent = "0 is not valid. Use -1 to -49 or 1 to 50."; }
    else if (value === 50) { hint.textContent = "Midfield"; }
    else if (value < 0) { hint.textContent = "Own " + Math.abs(value) + " yard line"; }
    else { hint.textContent = "Opponent " + value + " yard line"; }
  });

  // On the live entry page, put the cursor in the play name box so the coach can type right away.
  const playName = form.querySelector("#play_name");
  if (form.querySelector("input[name='submission_id']") && playName && window.innerWidth > 860) {
    playName.focus();
  }
}

/* ---------------------------------------------------------------- 3. client side validation */
function isWholeNumber(text) {
  return /^[+-]?\d+$/.test(String(text).trim());
}

function validatePlay(form) {
  const errors = [];
  const checked = function (name) { return form.querySelector("input[name='" + name + "']:checked"); };
  const value = function (id) { return form.querySelector("#" + id).value.trim(); };

  if (!checked("quarter")) errors.push({ msg: "Choose a quarter.", el: form.querySelector("input[name='quarter']").closest(".toggle-group") });
  if (!checked("down")) errors.push({ msg: "Choose a down.", el: form.querySelector("input[name='down']").closest(".toggle-group") });

  const distance = value("distance");
  if (!isWholeNumber(distance) || +distance < 1 || +distance > 99) errors.push({ msg: "Distance must be a whole number from 1 to 99.", el: form.querySelector("#distance") });

  const yardLine = value("yard_line");
  if (!isWholeNumber(yardLine) || +yardLine < -49 || +yardLine > 50 || +yardLine === 0) {
    errors.push({ msg: "Yard line must be -49 to -1 (own side) or 1 to 50 (opponent side, 50 = midfield).", el: form.querySelector("#yard_line") });
  }

  if (!value("play_name") && !value("band_number")) {
    errors.push({ msg: "Enter a play name or a wristband number.", el: form.querySelector("#play_name") });
  }

  const type = checked("play_type");
  if (!type) errors.push({ msg: "Choose Run or Pass.", el: form.querySelector("input[name='play_type']").closest(".toggle-group") });

  const yards = value("yards");
  if (!isWholeNumber(yards) || +yards < -99 || +yards > 99) errors.push({ msg: "Yards must be a whole number from -99 to 99.", el: form.querySelector("#yards") });

  const rushers = value("rushers");
  if (rushers !== "" && (!isWholeNumber(rushers) || +rushers < 0 || +rushers > 11)) errors.push({ msg: "Defensive rushers must be 0 to 11.", el: form.querySelector("#rushers") });

  if (type && type.value === "Pass") {
    const result = checked("completed");
    if (!result) errors.push({ msg: "Choose Complete or Incomplete for the pass.", el: form.querySelector("[data-completion-field] .toggle-group") });
    else if (result.value === "0" && +yards > 0) errors.push({ msg: "An incomplete pass cannot gain yards.", el: form.querySelector("#yards") });
  }
  return errors;
}

function validateGame(form) {
  const errors = [];
  const opponent = form.querySelector("#opponent");
  const location = form.querySelector("#location");
  const gameDate = form.querySelector("#game_date");
  if (!opponent.value.trim()) errors.push({ msg: "Enter the opponent.", el: opponent });
  if (!gameDate.value) errors.push({ msg: "Choose the game date.", el: gameDate });
  if (!location.value.trim()) errors.push({ msg: "Enter the game location (City, State).", el: location });
  return errors;
}

function validateWeather(form) {
  const errors = [];
  const location = form.querySelector("#w-location");
  const day = form.querySelector("#w-date");
  if (!location.value.trim()) errors.push({ msg: "Enter a location such as Auburn, AL.", el: location });
  if (!day.value) errors.push({ msg: "Choose a date.", el: day });
  return errors;
}

const VALIDATORS = { play: validatePlay, game: validateGame, weather: validateWeather };

function setupFormValidation() {
  document.querySelectorAll("form[data-validate]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const validator = VALIDATORS[form.dataset.validate];
      const errors = validator(form);
      const box = form.querySelector("[data-errors]");

      form.querySelectorAll(".invalid").forEach(function (el) { el.classList.remove("invalid"); });

      if (errors.length > 0) {
        // Stop the form from being sent and show what needs fixing.
        event.preventDefault();
        event.stopImmediatePropagation();
        if (box) {
          box.innerHTML = "";
          errors.forEach(function (error) {
            const p = document.createElement("p");
            p.textContent = error.msg;   // textContent (not innerHTML) so text is never treated as HTML
            box.appendChild(p);
          });
        }
        errors.forEach(function (error) { if (error.el) error.el.classList.add("invalid"); });
        if (box) box.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
      lockSubmit(form);
    });
  });
}

/* ---------------------------------------------------------------- 6. double submit + loading */
function lockSubmit(form) {
  // Disable the submit button right away so a double tap cannot save the play twice.
  const button = form.querySelector("[data-submit]") || form.querySelector("button[type='submit']");
  if (button && !button.disabled) {
    button.dataset.originalText = button.textContent;
    button.textContent = "Saving…";
    // Wait a tick so the browser still sends the form before the button is disabled.
    setTimeout(function () { button.disabled = true; }, 0);
  }
}

function setupLoadingForms() {
  document.querySelectorAll("form[data-loading-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      const card = form.closest(".card");
      const loading = card ? card.querySelector("[data-loading]") : null;
      if (loading) loading.hidden = false;
      const button = form.querySelector("[data-submit]") || form.querySelector("button[type='submit']");
      if (button) {
        button.textContent = "Working…";
        setTimeout(function () { button.disabled = true; }, 0);
      }
    });
  });

  // Any other POST form (deletes, selects) also gets double submit protection.
  document.querySelectorAll("form[method='post']:not([data-validate]):not([data-loading-form])").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (event.defaultPrevented) return;
      const button = form.querySelector("button[type='submit']");
      if (button) setTimeout(function () { button.disabled = true; }, 0);
    });
  });

  // When the user presses Back, browsers may restore disabled buttons; turn them back on.
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("button[disabled][data-original-text]").forEach(function (button) {
      button.disabled = false;
      button.textContent = button.dataset.originalText;
    });
  });
}

/* ---------------------------------------------------------------- 7. auto filters */
function setupAutoFilters() {
  const form = document.querySelector("form[data-auto-filter]");
  if (!form) return;
  // Changing any dropdown immediately reloads the tendencies with that filter.
  form.querySelectorAll("select").forEach(function (select) {
    select.addEventListener("change", function () { form.submit(); });
  });
}

function setupPrintButton() {
  const button = document.querySelector("[data-print]");
  if (button) button.addEventListener("click", function () { window.print(); });
}
