self.addEventListener('push', event => {
  let data = {};
  try { data = event.data.json(); } catch {}
  event.waitUntil(self.registration.showNotification(data.title || 'AlquimIA', {
    body: data.body || 'Seu resumo diário está disponível.',
    icon: '/icons/icon-192.png'
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(clients.openWindow('/#routine'));
});
