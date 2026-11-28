// Umbrel defaults for every Lampa client that loads Lampa from this server.
// Mounted as /lampac/plugins/override/lampainit-invc.js. Lampac fills in {localhost}.
var lampainit_invc = {};

// The bundled TorrServer runs on the same host as Lampac, on port 8090.
function umbrelTorrServerUrl() {
  var a = document.createElement('a');
  a.href = '{localhost}';
  return a.protocol + '//' + a.hostname + ':8090';
}

// Lampa is ready to use.
lampainit_invc.appload = function appload() {
  // Every start, so clients set up before this file existed get it too.
  if (!Lampa.Storage.get('torrserver_url', '')) {
    Lampa.Storage.set('torrserver_url', umbrelTorrServerUrl());
    Lampa.Storage.set('torrserver_use_link', 'one');
  }
};

// Lampa is fully loaded.
lampainit_invc.appready = function appready() {};

// Runs once, the first time a device opens Lampa.
lampainit_invc.first_initiale = function firstinitiale() {
  Lampa.Storage.set('language', 'uk');
};
