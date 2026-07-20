export const elements = {
  authView: document.querySelector("#auth-view"),
  chatView: document.querySelector("#chat-view"),
  userMenu: document.querySelector("#user-menu"),
  currentUser: document.querySelector("#current-user"),
  status: document.querySelector("#status-message"),
  groupsList: document.querySelector("#groups-list"),
  activeGroupName: document.querySelector("#active-group-name"),
  noGroupPlaceholder: document.querySelector("#no-group-placeholder"),
  conversation: document.querySelector("#conversation"),
  messagesList: document.querySelector("#messages-list"),
  emptyMessages: document.querySelector("#empty-messages"),
  messageForm: document.querySelector("#message-form"),
  loadOlderButton: document.querySelector("#load-older-button"),
  reloadMessagesButton: document.querySelector("#reload-messages-button"),
};

export function showAuthenticatedView(user) {
  elements.authView.hidden = true;
  elements.chatView.hidden = false;
  elements.userMenu.hidden = false;
  elements.currentUser.textContent = `${user.full_name} · ${user.email}`;
}

export function showGuestView() {
  elements.authView.hidden = false;
  elements.chatView.hidden = true;
  elements.userMenu.hidden = true;
  closeConversation();
}

export function showStatus(message, isError = false) {
  elements.status.textContent = message;
  elements.status.classList.toggle("error", isError);
  elements.status.hidden = false;
}

export function clearStatus() {
  elements.status.hidden = true;
  elements.status.textContent = "";
  elements.status.classList.remove("error");
}

export function renderGroups(groups, activeGroupId, onChoose) {
  elements.groupsList.replaceChildren();
  if (groups.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No groups exist yet.";
    elements.groupsList.append(empty);
    return;
  }

  for (const group of groups) {
    const row = document.createElement("div");
    row.className = "group-row";
    row.classList.toggle("active", group.id === activeGroupId);

    const name = document.createElement("span");
    name.className = "group-name";
    name.textContent = group.name;

    const button = document.createElement("button");
    button.className = "button button-secondary";
    button.type = "button";
    button.textContent = group.is_member ? "Open" : "Join";
    button.addEventListener("click", () => onChoose(group));

    row.append(name, button);
    elements.groupsList.append(row);
  }
}

export function openConversation(group, messages, currentUserId, hasMore) {
  elements.activeGroupName.textContent = group.name;
  elements.noGroupPlaceholder.hidden = true;
  elements.conversation.hidden = false;
  elements.messageForm.hidden = false;
  elements.reloadMessagesButton.disabled = false;
  renderMessages(messages, currentUserId, hasMore);
}

export function closeConversation() {
  elements.activeGroupName.textContent = "Choose a group";
  elements.noGroupPlaceholder.hidden = false;
  elements.conversation.hidden = true;
  elements.messageForm.hidden = true;
  elements.reloadMessagesButton.disabled = true;
  elements.messagesList.replaceChildren();
}

export function renderMessages(messages, currentUserId, hasMore) {
  elements.messagesList.replaceChildren();
  elements.emptyMessages.hidden = messages.length !== 0;
  elements.loadOlderButton.disabled = !hasMore;
  elements.loadOlderButton.textContent = hasMore
    ? "Load older messages"
    : "No older messages";

  for (const message of messages) {
    const item = document.createElement("li");
    item.className = "message";
    item.classList.toggle("mine", message.sender_id === currentUserId);

    const meta = document.createElement("div");
    meta.className = "message-meta";
    const sender = document.createElement("span");
    sender.textContent = message.sender_id === null
      ? "System"
      : message.sender_id === currentUserId
        ? "You"
        : `User ${message.sender_id}`;
    const timestamp = document.createElement("time");
    timestamp.dateTime = message.created_at;
    timestamp.textContent = new Date(message.created_at).toLocaleString();
    meta.append(sender, timestamp);

    const content = document.createElement("p");
    content.className = "message-content";
    content.textContent = message.content;
    item.append(meta, content);
    elements.messagesList.append(item);
  }

  elements.messagesList.scrollTop = elements.messagesList.scrollHeight;
}
