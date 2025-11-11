document.addEventListener("DOMContentLoaded", () => {
  var socket = io();

  // Recoger clubId y username desde atributos data- del body o algún contenedor
  const clubId = document.body.getAttribute('data-club-id');
  const username = document.body.getAttribute('data-username');

  // Unirse a la sala del club
  socket.emit('join', { club_id: clubId });

  // Escuchar mensajes entrantes
  socket.on('receive_message', (msg) => {
    const chat = document.getElementById("chat"); // Usar el id real que tengas en tu HTML
    if (chat) {
      const p = document.createElement("p");
      p.innerHTML = `<strong>${msg.username}</strong>: ${msg.content} <small>${msg.created_at}</small>`;
      chat.appendChild(p);
      chat.scrollTop = chat.scrollHeight;
    }
  });

  const sendBtn = document.getElementById("send-btn");
  if (sendBtn) {
    sendBtn.addEventListener("click", () => {
      const input = document.getElementById("message-input");
      const content = input.value.trim();
      if (content) {
        socket.emit('send_message', { club_id: clubId, username: username, content: content });
        input.value = "";
      }
    });
  }
});
