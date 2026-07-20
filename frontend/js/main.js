import { ApiError } from "./api.js";
import {
  consumeGoogleLoginFragment,
  getCurrentUser,
  hasSession,
  login,
  logout,
  registerAccount,
  startGoogleLogin,
} from "./auth.js";
import {
  createGroup,
  getGroup,
  joinGroup,
  listGroups,
} from "./groups.js";
import { loadMessages, sendMessage } from "./messages.js";
import {
  clearStatus,
  closeConversation,
  elements,
  openConversation,
  renderGroups,
  renderMessages,
  showAuthenticatedView,
  showGuestView,
  showStatus,
} from "./ui.js";

const state = {
  user: null,
  groups: [],
  activeGroup: null,
  messages: [],
  hasOlderMessages: false,
};

function reportError(error) {
  const message = error instanceof ApiError ? error.message : "An unexpected error occurred.";
  showStatus(message, true);
}

function resetChatState() {
  state.user = null;
  state.groups = [];
  state.activeGroup = null;
  state.messages = [];
  state.hasOlderMessages = false;
}

async function enterApplication() {
  state.user = await getCurrentUser();
  showAuthenticatedView(state.user);
  await refreshGroups();
}

async function refreshGroups() {
  state.groups = await listGroups();
  renderGroups(state.groups, state.activeGroup?.id, chooseGroup);
}

async function chooseGroup(group) {
  clearStatus();
  try {
    if (!group.is_member) {
      await joinGroup(group.id);
      await refreshGroups();
      group = state.groups.find((item) => item.id === group.id);
    }

    state.activeGroup = await getGroup(group.id);
    const page = await loadMessages(group.id);
    state.messages = page.items;
    state.hasOlderMessages = page.has_more;
    openConversation(
      state.activeGroup,
      state.messages,
      state.user.id,
      state.hasOlderMessages,
    );
    renderGroups(state.groups, state.activeGroup.id, chooseGroup);
  } catch (error) {
    reportError(error);
  }
}

document.querySelector("#register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  const form = event.currentTarget;
  const data = new FormData(form);
  try {
    await registerAccount({
      full_name: data.get("full_name"),
      email: data.get("email"),
      password: data.get("password"),
    });
    const loginEmail = document.querySelector('#login-form input[name="email"]');
    loginEmail.value = data.get("email");
    form.reset();
    showStatus("Account created. You can now log in.");
  } catch (error) {
    reportError(error);
  }
});

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  const form = event.currentTarget;
  const data = new FormData(form);
  try {
    await login({ email: data.get("email"), password: data.get("password") });
    form.reset();
    await enterApplication();
    showStatus("Logged in successfully.");
  } catch (error) {
    reportError(error);
  }
});

document.querySelector("#google-login-button").addEventListener("click", startGoogleLogin);

document.querySelector("#logout-button").addEventListener("click", () => {
  logout();
  resetChatState();
  showGuestView();
  showStatus("You have been logged out.");
});

document.querySelector("#refresh-groups-button").addEventListener("click", async () => {
  clearStatus();
  try {
    await refreshGroups();
  } catch (error) {
    reportError(error);
  }
});

document.querySelector("#create-group-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearStatus();
  const form = event.currentTarget;
  const name = new FormData(form).get("name");
  try {
    const created = await createGroup(name);
    form.reset();
    await refreshGroups();
    const group = state.groups.find((item) => item.id === created.id);
    await chooseGroup(group);
  } catch (error) {
    reportError(error);
  }
});

elements.reloadMessagesButton.addEventListener("click", async () => {
  if (!state.activeGroup) return;
  clearStatus();
  try {
    const page = await loadMessages(state.activeGroup.id);
    state.messages = page.items;
    state.hasOlderMessages = page.has_more;
    renderMessages(state.messages, state.user.id, state.hasOlderMessages);
  } catch (error) {
    reportError(error);
  }
});

elements.loadOlderButton.addEventListener("click", async () => {
  if (!state.activeGroup || state.messages.length === 0) return;
  clearStatus();
  try {
    const page = await loadMessages(state.activeGroup.id, {
      beforeId: state.messages[0].id,
    });
    const knownIds = new Set(state.messages.map((message) => message.id));
    state.messages = [
      ...page.items.filter((message) => !knownIds.has(message.id)),
      ...state.messages,
    ];
    state.hasOlderMessages = page.has_more;
    renderMessages(state.messages, state.user.id, state.hasOlderMessages);
  } catch (error) {
    reportError(error);
  }
});

elements.messageForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.activeGroup) return;
  clearStatus();
  const form = event.currentTarget;
  const content = new FormData(form).get("content");
  try {
    const created = await sendMessage(state.activeGroup.id, content);
    state.messages.push(created);
    form.reset();
    renderMessages(state.messages, state.user.id, state.hasOlderMessages);
  } catch (error) {
    reportError(error);
  }
});

async function initialize() {
  consumeGoogleLoginFragment();
  if (!hasSession()) {
    showGuestView();
    return;
  }

  try {
    await enterApplication();
  } catch (error) {
    logout();
    resetChatState();
    showGuestView();
    reportError(error);
  }
}

closeConversation();
initialize();
