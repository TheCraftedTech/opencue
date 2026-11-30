/* Einstellungen der Visitenkarte in OpenCue: nur die Footer-Leiste (aus der config.js der Website uebernommen).
   imageHosts ist leer: es werden nie Bilder aus dem Internet geladen. */
window.TCT_CARD_CONFIG = {
  publicUrl: 'https://thecraftedtech.github.io/business-card.html',
  allowedEmails: [],
  imageHosts: [],
  publicCards: {
    powered: {
      label: 'Footer-Leiste',
      layout: 'badge',
      name: 'TheCraftedTech',
      title: 'Powered by',
      width: '340',
      radius: '12',
      logolink: '1',
      fields: [
        'website:https://thecraftedtech.github.io/|Website',
        'github:TheCraftedTech|GitHub'
      ]
    }
  }
};
