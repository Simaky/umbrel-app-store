// Umbrel defaults for every Lampa client that loads Lampa from this server.
// Mounted as /lampac/plugins/override/lampainit-invc.js. Lampac fills in {localhost}.
var lampainit_invc = {};

// The bundled TorrServer runs on the same host as Lampac, on port 8090.
function umbrelTorrServerUrl() {
  var a = document.createElement('a');
  a.href = '{localhost}';
  return a.protocol + '//' + a.hostname + ':8090';
}

// Lampa is ready to use. Runs on every start, so clients set up before this
// file existed, or pointed at other servers, get fixed too.
lampainit_invc.appload = function appload() {
  if (!Lampa.Storage.get('torrserver_url', '')) {
    Lampa.Storage.set('torrserver_url', umbrelTorrServerUrl());
    Lampa.Storage.set('torrserver_use_link', 'one');
  }

  // Torrent search goes to JacRed on this server, which searches the trackers.
  var jachost = '{localhost}'.replace(/^https?:\/\//, '');
  if (Lampa.Storage.get('jackett_url', '') !== jachost) {
    Lampa.Storage.set('parser_use', 'true');
    Lampa.Storage.set('parser_torrent_type', 'jackett');
    Lampa.Storage.set('jackett_url', jachost);
    Lampa.Storage.set('jackett_key', '1');
  }

  // The 18+ module is off on this server; drop its plugin from older clients.
  var stale = Lampa.Plugins.get().filter(function (p) { return /\/sisi\.js(\?|$)/.test(p.url); });
  // Plugins.remove takes the plugin object itself, not its URL.
  stale.forEach(function (p) { Lampa.Plugins.remove(p); });
};

// Lampa is fully loaded.
lampainit_invc.appready = function appready() {};

// Runs once, the first time a device opens Lampa.
lampainit_invc.first_initiale = function firstinitiale() {
  Lampa.Storage.set('language', 'uk');
};
