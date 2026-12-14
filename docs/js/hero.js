// Testata di ogni sezione, con un'immagine ufficiale di Battlefield 6.
// Le immagini arrivano dai server di Steam: non sono copiate nel progetto. Senza rete resta lo sfondo.
import { el } from './dom.js';

const STEAM = 'https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2807960';
// focus: quale altezza dell'immagine tenere in vista, dato che la testata ne mostra solo una fascia
const IMAGES = {
  squad: { id: '1d5531516c4357004dd8056d0094bd68b5ff1aad', focus: '18%' },
  sniper: { id: '79e76179d287e79a152c370dceb5e9453cc194a0', focus: '10%' },
  assault: { id: '539f35d16112e907d311b98ba01be7dd82806dd8', focus: '45%' },
  helicopter: { id: '77dfbb04be38fd599aeba306f4d989d864dba114', focus: '32%' },
  rescue: { id: 'd95e4df6ce9fdb0466d03b2dcd5877f98220fa73', focus: '12%' },
  tank: { id: '0ce4ca2fe278fa33a9b6da52386f877eefdd947d', focus: '40%' },
  trench: { id: 'c7d7e1f281dc290342cb08abb9e11fa58af5841c', focus: '45%' },
};

export function hero({ image, title, text }) {
  const { id, focus } = IMAGES[image];
  return [
    el('div', {
      class: 'picture',
      style: `background-image: url("${STEAM}/${id}/ss_${id}.1920x1080.jpg"); background-position-y: ${focus}`,
    }),
    el('div', { class: 'caption' }, el('h2', {}, title), el('p', {}, text)),
  ];
}
