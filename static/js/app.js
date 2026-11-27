// GeoSync global interactions: sidebar, icons and toasts.
(function () {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebar-overlay');

  function openSidebar() {
    if (!sidebar) return;
    sidebar.classList.remove('-translate-x-full');
    overlay?.classList.remove('hidden');
    document.body.classList.add('overflow-hidden', 'lg:overflow-auto');
  }

  function closeSidebar() {
    if (!sidebar) return;
    sidebar.classList.add('-translate-x-full');
    overlay?.classList.add('hidden');
    document.body.classList.remove('overflow-hidden', 'lg:overflow-auto');
  }

  document.getElementById('open-sidebar')?.addEventListener('click', openSidebar);
  document.getElementById('close-sidebar')?.addEventListener('click', closeSidebar);
  overlay?.addEventListener('click', closeSidebar);

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') closeSidebar();
  });

  // Dismissible toasts
  document.querySelectorAll('[data-dismiss]').forEach(function (button) {
    button.addEventListener('click', function () {
      const toast = button.closest('.toast');
      if (!toast) return;
      toast.classList.add('is-leaving');
      setTimeout(function () {
        toast.remove();
      }, 240);
    });
  });

  document.querySelectorAll('.toast').forEach(function (toast) {
    setTimeout(function () {
      if (!toast.isConnected) return;
      toast.classList.add('is-leaving');
      setTimeout(function () {
        toast.remove();
      }, 240);
    }, 6500);
  });

  // Render Lucide icons once the DOM is ready.
  if (window.lucide) {
    window.lucide.createIcons();
  }
})();

// Shared helper for map pages.
window.GeoSync = window.GeoSync || {};

window.GeoSync.statusColor = function (status) {
  if (status === 'verified') return '#10b981';
  if (status === 'rejected') return '#f43f5e';
  return '#f59e0b';
};

window.GeoSync.buildPin = function (color, pulse) {
  return (
    '<div class="pin-wrap" style="--pin:' + color + '">' +
    '<span class="pin-halo"></span>' +
    '<span class="pin-dot"></span>' +
    '</div>'
  );
};

window.GeoSync.escapeHtml = function (value) {
  return String(value == null ? '' : value).replace(/[&<>"']/g, function (character) {
    return {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[character];
  });
};

window.GeoSync.popupHtml = function (record) {
  const statusClass = ['verified', 'pending', 'rejected'].includes(record.status_key)
    ? record.status_key
    : 'pending';
  const area = record.area ? record.area + ' m²' : 'Not recorded';
  const esc = window.GeoSync.escapeHtml;
  return (
    '<div class="gp">' +
      '<div class="gp-head">' +
        '<span class="gp-id">' + esc(record.parcel_id) + '</span>' +
        '<span class="gp-badge ' + statusClass + '">' + esc(record.status) + '</span>' +
      '</div>' +
      '<p class="gp-owner">' + esc(record.owner_name) + '</p>' +
      '<div class="gp-row"><span>Land use</span><span>' + esc(record.land_use) + '</span></div>' +
      '<div class="gp-row"><span>Area</span><span>' + esc(area) + '</span></div>' +
      '<div class="gp-row"><span>Survey no.</span><span>' + esc(record.survey_number) + '</span></div>' +
      '<a class="gp-link" href="' + esc(record.url) + '">View full record →</a>' +
    '</div>'
  );
};
