// Testata di ogni sezione, con un'immagine ufficiale di Battlefield 6.
// Le immagini arrivano dai server di Steam: non sono copiate nel progetto. Senza rete resta lo sfondo.
import { el } from './dom.js';

const STEAM = 'https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2807960';
const screenshot = (id) => `${id}/ss_${id}.1920x1080.jpg`;
// focus: quale altezza dell'immagine tenere in vista, dato che la testata ne mostra solo una fascia
const IMAGES = {
  cover: { file: 'library_hero.jpg', focus: '38%' },      // la copertina del gioco: la squadra al tramonto
  sniper: { file: screenshot('79e76179d287e79a152c370dceb5e9453cc194a0'), focus: '10%' },
  assault: { file: screenshot('539f35d16112e907d311b98ba01be7dd82806dd8'), focus: '45%' },
  helicopter: { file: screenshot('77dfbb04be38fd599aeba306f4d989d864dba114'), focus: '32%' },
  rescue: { file: screenshot('d95e4df6ce9fdb0466d03b2dcd5877f98220fa73'), focus: '12%' },
  tank: { file: screenshot('0ce4ca2fe278fa33a9b6da52386f877eefdd947d'), focus: '40%' },
  trench: { file: screenshot('c7d7e1f281dc290342cb08abb9e11fa58af5841c'), focus: '45%' },
  advance: { file: screenshot('3fa43fc25c65c447ef3b50764c3aa047ba2b8ff0'), focus: '30%' },
  squad: { file: screenshot('1d5531516c4357004dd8056d0094bd68b5ff1aad'), focus: '35%' },      // una squadra di quattro
};

export function hero({ image, title, text }) {
  const { file, focus } = IMAGES[image];
  return [
    el('div', {
      class: 'picture',
      style: `background-image: url("${STEAM}/${file}"); background-position-y: ${focus}`,
    }),
    el('div', { class: 'caption' }, el('h2', {}, title), el('p', {}, text)),
  ];
}
