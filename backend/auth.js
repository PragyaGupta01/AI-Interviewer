function showAuthError(message) {
  const error = document.getElementById("authError");
  if (error) error.textContent = message || "Something went wrong. Please try again.";
}

async function submitAuth(path, payload, button) {
  showAuthError("");
  if (button) button.disabled = true;
  try {
    const response = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to continue.");
    window.location.assign(data.redirect || "/dashboard");
  } catch (error) {
    showAuthError(error.message);
  } finally {
    if (button) button.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const login = document.getElementById("loginForm");
  if (login) {
    login.addEventListener("submit", event => {
      event.preventDefault();
      submitAuth("/api/auth/login", {
        email: document.getElementById("email").value,
        password: document.getElementById("password").value,
        remember_me: document.getElementById("rememberMe").checked
      }, document.getElementById("submitButton"));
    });
    if (new URLSearchParams(window.location.search).has("expired")) {
      showAuthError("Your session expired. Sign in again to continue.");
    }
  }

  const signup = document.getElementById("signupForm");
  if (signup) {
    signup.addEventListener("submit", event => {
      event.preventDefault();
      const password = document.getElementById("password").value;
      if (password !== document.getElementById("confirmPassword").value) {
        showAuthError("Your passwords do not match.");
        return;
      }
      submitAuth("/api/auth/signup", {
        name: document.getElementById("name").value,
        email: document.getElementById("email").value,
        password
      }, document.getElementById("submitButton"));
    });
  }

  document.querySelectorAll("[data-demo]").forEach(button => {
    button.addEventListener("click", () => submitAuth(
      "/api/auth/demo", {}, button
    ));
  });

  document.querySelectorAll("[data-password-toggle]").forEach(button => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.passwordToggle);
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.textContent = show ? "Hide" : "Show";
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
      button.setAttribute("aria-pressed", String(show));
    });
  });

  const navToggle = document.getElementById("navToggle");
  const navCollapse = document.getElementById("navCollapse");
  if (navToggle && navCollapse) {
    const closeNavigation = () => {
      navCollapse.classList.remove("is-open");
      navToggle.setAttribute("aria-expanded", "false");
      navToggle.setAttribute("aria-label", "Open navigation");
    };
    navToggle.addEventListener("click", () => {
      const isOpen = navCollapse.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", String(isOpen));
      navToggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
    });
    navCollapse.querySelectorAll("a").forEach(link => {
      link.addEventListener("click", closeNavigation);
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") closeNavigation();
    });
  }
});
