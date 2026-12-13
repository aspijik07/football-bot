import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const MATCH_STOP_WORDS = new Set([
  'club', 'atletico', 'atlético', 'ca', 'cd', 'cf', 'fc', 'sp', 'sc', 'ad',
  'de', 'la', 'del', 'el', 'los', 'las', 'da', 'do', 'dos', 'das', 'e',
  'deportivo', 'deportiva', 'sport', 'social', 'asociacion', 'asociación'
]);

const ESPN_LEAGUES = [
  { slug: 'arg.1', league: 'Liga Profesional', country: 'Argentina', badgeClass: 'badge-argentina' },
  { slug: 'arg.copa', league: 'Copa Argentina', country: 'Argentina', badgeClass: 'badge-argentina' },
  { slug: 'bra.1', league: 'Série A', country: 'Brazil', badgeClass: 'badge-brazil' },
  { slug: 'bra.copa_do_brazil', league: 'Copa do Brasil', country: 'Brazil', badgeClass: 'badge-brazil' },
  { slug: 'conmebol.libertadores', league: 'Copa Libertadores', country: 'South America', badgeClass: 'badge-libertadores' },
  { slug: 'conmebol.sudamericana', league: 'Copa Sudamericana', country: 'South America', badgeClass: 'badge-sudamericana' },
  { slug: 'conmebol.recopa', league: 'Recopa Sudamericana', country: 'South America', badgeClass: 'badge-libertadores' },
  { slug: 'uefa.nations', league: 'UEFA Nations League', country: 'Europe', badgeClass: 'badge-nationsleague' },
  { slug: 'esp.1', league: 'La Liga ES', country: 'Spain', badgeClass: 'badge-laliga' },
  { slug: 'eng.1', league: 'Premier League', country: 'England', badgeClass: 'badge-premier' },
  { slug: 'fra.1', league: 'Ligue 1 FR', country: 'France', badgeClass: 'badge-ligue1' },
  { slug: 'uefa.champions', league: 'UEFA Champions League', country: 'Europe', badgeClass: 'badge-ucl' }
];

const TEAM_CANON_MAP = {
  'athleticopr': 'athleticoparanaense',
  'atleticopr': 'athleticoparanaense',
  'atleticomg': 'atleticomineiro',
  'atleticogo': 'atleticogoianiense',
  'rbbragantino': 'redbullbragantino',
  'bragantino': 'redbullbragantino',
  'vasco': 'vascodagama',
  'inter': 'internacional',
  'boca': 'bocajuniors',
  'cabj': 'bocajuniors',
  'river': 'riverplate',
  'carp': 'riverplate',
  'rosario': 'rosariocentral',
  'centralcordobasde': 'centralcordoba',
  'centralcordobadesantiago': 'centralcordoba',
  'gimnasialp': 'gimnasialaplata',
  'gimnasiayesgrimalaplata': 'gimnasialaplata',
  'estudianteslp': 'estudiantesdelaplata',
  'estudiantes': 'estudiantesdelaplata',
  'independienteriv': 'independienterivadavia',
  'newells': 'newellsoldboys',
  'newellsoldboys': 'newellsoldboys',
  'racing': 'racingclub',
  'velez': 'velezsarsfield',
  'sanlorenzo': 'sanlorenzodealmagro',
  'tallerescordoba': 'talleres',
  'talleresdecordoba': 'talleres',
  'argentinos': 'argentinosjuniors',
  'defensa': 'defensayjusticia',
  'atltucuman': 'atleticotucuman',
  'barracas': 'barracascentral',
  'deportivorietra': 'deportivoriestra',
  'penarol': 'penarol',
  'athleticoparanaense': 'athleticoparanaense',
  'atleticodemadrid': 'atleticomadrid',
  'valenciacf': 'valencia',
  'olympiquedemarsella': 'marseille',
  'olympiquemarseille': 'marseille',
  'olympiquelyonnais': 'lyon',
  'olympiquelyon': 'lyon',
  'afcbournemouth': 'bournemouth',
  'parissaintgermain': 'psg',
  'realbetisbalompie': 'realbetis',
  'athleticbilbao': 'athleticclub',
  'rcdespanyol': 'espanyol',
  'celtadevigo': 'celtavigo',
  'deportivoalaves': 'alaves',
  'sevillafc': 'sevilla',
  'villarrealcf': 'villarreal',
  'gironafc': 'girona',
  'rayovallecano': 'rayovallecano'
};

export function normalizeTeam(name) {
  if (!name) return '';
  let n = String(name)
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
  const prefixes = ['club atletico ', 'ca ', 'cd ', 'cf ', 'fc ', 'ad ', 'sc ', 'ec ', 'se ', 'cr '];
  for (const prefix of prefixes) {
    if (n.startsWith(prefix)) {
      n = n.slice(prefix.length);
      break;
    }
  }
  const stripped = n.replace(/[^a-z0-9]/gi, '');
  return TEAM_CANON_MAP[stripped] || stripped;
}

export function cleanNameForMatching(text) {
  if (!text) return '';
  return String(text)
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

export function extractTeamTokens(teamName) {
  const clean = cleanNameForMatching(teamName);
  const words = clean.split(' ');
  let tokens = words.filter(w => !MATCH_STOP_WORDS.has(w) && w.length >= 3);
  if (!tokens.length) {
    tokens = words.filter(w => w.length >= 3);
  }
  return { tokens, clean };
}

function singleTeamMatches(teamA, teamB) {
  const nA = normalizeTeam(teamA);
  const nB = normalizeTeam(teamB);
  if (!nA || !nB) return false;
  if (nA === nB) return true;
  if (nA.length >= 4 && nB.length >= 4 && (nA.includes(nB) || nB.includes(nA))) return true;
  const { tokens: tA } = extractTeamTokens(teamA);
  const { tokens: tB } = extractTeamTokens(teamB);
  if (tA.length > 0 && tB.length > 0) {
    const setB = new Set(tB);
    const shared = tA.filter(t => setB.has(t));
    if (shared.length > 0 && shared.some(t => t.length >= 4)) return true;
  }
  return false;
}

export function matchFixtureTeams(homeA, awayA, homeB, awayB) {
  return singleTeamMatches(homeA, homeB) && singleTeamMatches(awayA, awayB);
}

export function getLeagueBadgeInfo(leagueName, countryName) {
  const lg = (leagueName || '').toLowerCase();
  const cc = (countryName || '').toLowerCase();
  const full = `${cc} ${lg}`;

  if (
    lg.includes('champions league') &&
    !['women', 'femenina', 'youth', 'u19', 'u21', 'afc', 'caf', 'concacaf', 'ofc', 'asia', 'africa', 'arab'].some(x => full.includes(x))
  ) {
    return { badgeClass: 'badge-ucl', cleanLeague: 'UEFA Champions League', cleanCountry: 'Europe' };
  }
  if (
    (['esp', 'spain', 'españa', 'espana'].some(k => cc.includes(k)) || lg.includes('laliga') || lg.includes('la liga es')) &&
    ['laliga', 'la liga', 'primera división', 'primera division'].some(k => lg.includes(k)) &&
    !['laliga 2', 'laliga2', 'hypermotion', 'segunda', 'femenina', 'women', 'liga f', 'rfef'].some(x => lg.includes(x))
  ) {
    return { badgeClass: 'badge-laliga', cleanLeague: 'La Liga ES', cleanCountry: 'Spain' };
  }
  if (
    ['eng', 'england', 'gbr'].some(k => cc.includes(k)) &&
    lg.includes('premier league') &&
    !['2', 'u21', 'u18', 'women', 'wsl', 'cup', 'international', 'pl2'].some(x => lg.includes(x))
  ) {
    return { badgeClass: 'badge-premier', cleanLeague: 'Premier League', cleanCountry: 'England' };
  }
  if (
    ['fra', 'france'].some(k => cc.includes(k)) &&
    lg.includes('ligue 1') &&
    !['ligue 2', 'women', 'féminine', 'feminine', 'premiere ligue', 'arkema', 'national'].some(x => lg.includes(x))
  ) {
    return { badgeClass: 'badge-ligue1', cleanLeague: 'Ligue 1 FR', cleanCountry: 'France' };
  }

  if (lg.includes('nations league') || lg.includes('uefa nations league') || full.includes('nations league')) {
    return { badgeClass: 'badge-nationsleague', cleanLeague: 'UEFA Nations League', cleanCountry: 'Europe' };
  }
  if (lg.includes('recopa')) {
    return { badgeClass: 'badge-libertadores', cleanLeague: 'Recopa Sudamericana', cleanCountry: 'South America' };
  }
  if (lg.includes('libertadores') || full.includes('libertadores')) {
    return { badgeClass: 'badge-libertadores', cleanLeague: 'Copa Libertadores', cleanCountry: 'South America' };
  }
  if (lg.includes('sudamericana') || full.includes('sudamericana')) {
    return { badgeClass: 'badge-sudamericana', cleanLeague: 'Copa Sudamericana', cleanCountry: 'South America' };
  }
  if (lg.includes('copa do brasil') || lg.includes('copa brasil') || lg.includes('copa do brazil') || full.includes('copa do brasil')) {
    return { badgeClass: 'badge-brazil', cleanLeague: 'Copa do Brasil', cleanCountry: 'Brazil' };
  }
  if (lg.includes('copa argentina') || full.includes('copa argentina')) {
    return { badgeClass: 'badge-argentina', cleanLeague: 'Copa Argentina', cleanCountry: 'Argentina' };
  }
  if (['argentina', 'arg', 'clausura', 'apertura', 'liga profesional'].some(k => full.includes(k))) {
    const cleanLg = lg.includes('clausura') ? 'Liga Profesional Clausura' : (lg.includes('apertura') ? 'Liga Profesional Apertura' : (leagueName || 'Liga Profesional'));
    return { badgeClass: 'badge-argentina', cleanLeague: cleanLg, cleanCountry: 'Argentina' };
  }

  const isBrazil = ['bra', 'brazil', 'brasil'].some(k => cc.includes(k)) || ['brazil', 'brasil', 'brasileir'].some(k => lg.includes(k));
  if (isBrazil && ['série a', 'serie a', 'brasileirão', 'brasileiro', 'paulistão', 'carioca', 'copa do brasil'].some(k => lg.includes(k))) {
    return { badgeClass: 'badge-brazil', cleanLeague: 'Série A', cleanCountry: 'Brazil' };
  }

  return { badgeClass: 'badge-default', cleanLeague: leagueName, cleanCountry: countryName || 'LATAM' };
}

export function isTargetMatch(leagueName, countryName) {
  const lg = (leagueName || '').toLowerCase();
  const cc = (countryName || '').toLowerCase();
  const full = `${cc} ${lg}`;

  if (lg.includes('copa paulista') || full.includes('copa paulista')) return false;

  if (lg.includes('nations league') || lg.includes('uefa nations league') || full.includes('nations league')) {
    return true;
  }

  if (
    lg.includes('champions league') &&
    !['women', 'femenina', 'youth', 'u19', 'u21', 'afc', 'caf', 'concacaf', 'ofc', 'asia', 'africa', 'arab'].some(x => full.includes(x))
  ) {
    return true;
  }

  if (
    (['esp', 'spain', 'españa', 'espana'].some(k => cc.includes(k)) || lg.includes('laliga') || lg.includes('la liga es')) &&
    ['laliga', 'la liga', 'primera división', 'primera division'].some(k => lg.includes(k)) &&
    !['laliga 2', 'laliga2', 'hypermotion', 'segunda', 'femenina', 'women', 'liga f', 'rfef'].some(x => lg.includes(x))
  ) {
    return true;
  }

  if (
    ['eng', 'england', 'gbr'].some(k => cc.includes(k)) &&
    lg.includes('premier league') &&
    !['2', 'u21', 'u18', 'women', 'wsl', 'cup', 'international', 'pl2'].some(x => lg.includes(x))
  ) {
    return true;
  }

  if (
    ['fra', 'france'].some(k => cc.includes(k)) &&
    lg.includes('ligue 1') &&
    !['ligue 2', 'women', 'féminine', 'feminine', 'premiere ligue', 'arkema', 'national'].some(x => lg.includes(x))
  ) {
    return true;
  }

  const nonTargetCountries = ['ita', 'italy', 'italia', 'esp', 'spain', 'españa', 'eng', 'england', 'ger', 'germany', 'fra', 'france', 'por', 'portugal', 'ned', 'saudi', 'mex'];
  if (nonTargetCountries.some(k => cc.includes(k))) return false;

  if (lg.includes('libertadores') || full.includes('libertadores')) return true;
  if (lg.includes('sudamericana') || full.includes('sudamericana')) return true;
  if (lg.includes('recopa')) return true;
  if (lg.includes('copa argentina') || full.includes('copa argentina')) return true;
  if (lg.includes('copa do brasil') || lg.includes('copa brasil') || lg.includes('copa do brazil') || full.includes('copa do brasil')) return true;

  if (cc.includes('arg') || full.includes('argentina')) {
    if (['liga profesional', 'copa argentina', 'clausura', 'apertura', 'supercopa', 'trofeo de campeones', 'copa de la liga'].some(k => lg.includes(k))) {
      return true;
    }
  }

  const isBrazil = ['bra', 'brazil', 'brasil'].some(k => cc.includes(k)) || ['brazil', 'brasil', 'brasileir'].some(k => lg.includes(k));
  if (isBrazil) {
    if (['série a', 'serie a', 'brasileir', 'paulistão', 'copa do brasil', 'carioca'].some(k => lg.includes(k))) {
      return true;
    }
  }

  return false;
}

export function isSharedTournament(leagueName, countryName = '') {
  const full = `${leagueName || ''} ${countryName || ''}`.toLowerCase();
  const sharedKeywords = ['libertadores', 'sudamericana', 'nations league', 'recopa'];
  return sharedKeywords.some(k => full.includes(k));
}

export function isEuroClubTournament(leagueName, countryName = '') {
  const lg = (leagueName || '').toLowerCase();
  const cc = (countryName || '').toLowerCase();
  return ['spain', 'england', 'france'].includes(cc)
    || lg.includes('champions league')
    || lg.includes('la liga')
    || lg.includes('premier league')
    || lg.includes('ligue 1');
}

export function getCategorizedChannels(leagueName, countryName, existingArg = null, existingBra = null) {
  const shared = isSharedTournament(leagueName, countryName);
  const euroClub = isEuroClubTournament(leagueName, countryName);
  const lg = (leagueName || '').toLowerCase();
  const cc = (countryName || '').toLowerCase();
  const full = `${cc} ${lg}`;

  const cleanExistingArg = Array.isArray(existingArg) ? [...new Set(existingArg.filter(Boolean))] : [];
  const cleanExistingBra = Array.isArray(existingBra) ? [...new Set(existingBra.filter(Boolean))] : [];

  if (shared || euroClub) {
    return {
      is_shared_league: shared,
      channels_arg: cleanExistingArg,
      channels_bra: cleanExistingBra
    };
  }

  const isBra = full.includes('brazil') || full.includes('brasil') || cc.includes('bra') || lg.includes('série a') || lg.includes('serie a') || lg.includes('copa do brasil') || lg.includes('paulistão');
  if (isBra) {
    return {
      is_shared_league: false,
      channels_arg: [],
      channels_bra: cleanExistingBra
    };
  }

  return {
    is_shared_league: false,
    channels_arg: cleanExistingArg,
    channels_bra: []
  };
}

export const XUI_PANEL_CHANNELS = {
  // ARGENTINA (ARG)
  'espn premium': { id: 41, name: 'ARG: ESPN PREMIUM', display: 'CH 41' },
  'tnt sports': { id: 42, name: 'ARG: TNT SPORTS', display: 'CH 42' },
  'tnt sports argentina': { id: 42, name: 'ARG: TNT SPORTS', display: 'CH 42' },
  'tnt sport': { id: 42, name: 'ARG: TNT SPORTS', display: 'CH 42' },
  'tyc sports': { id: 43, name: 'ARG: TYC SPORTS', display: 'CH 43' },
  'tyc sports play': { id: 43, name: 'ARG: TYC SPORTS', display: 'CH 43' },
  'espn 1': { id: 44, name: 'ARG: ESPN 1', display: 'CH 44' },
  'espn argentina': { id: 44, name: 'ARG: ESPN 1', display: 'CH 44' },
  'directv sports 1': { id: 45, name: 'ARG: DIRECTV SPORTS 1', display: 'CH 45' },
  'directv sports': { id: 45, name: 'ARG: DIRECTV SPORTS 1', display: 'CH 45' },
  'dsports 1': { id: 45, name: 'ARG: DIRECTV SPORTS 1', display: 'CH 45' },
  'dsports': { id: 45, name: 'ARG: DIRECTV SPORTS 1', display: 'CH 45' },
  'directv sports 2': { id: 101, name: 'ARG: DIRECTV SPORTS 2', display: 'CH 101' },
  'dsports 2': { id: 101, name: 'ARG: DIRECTV SPORTS 2', display: 'CH 101' },
  'fox sports 1': { id: 102, name: 'ARG: FOX SPORTS 1', display: 'CH 102' },
  'fox sports': { id: 102, name: 'ARG: FOX SPORTS 1', display: 'CH 102' },
  'fox sports argentina': { id: 102, name: 'ARG: FOX SPORTS 1', display: 'CH 102' },
  'fox sports 2': { id: 103, name: 'ARG: FOX SPORTS 2', display: 'CH 103' },
  'espn 2': { id: 107, name: 'ARG: ESPN 2', display: 'CH 107' },
  'espn 3': { id: 108, name: 'ARG: ESPN 3', display: 'CH 108' },
  'espn 4': { id: 109, name: 'ARG: ESPN 4', display: 'CH 109' },

  // BRAZIL (BR)
  'premiere 1': { id: 11, name: 'BR: Premiere 1', display: 'CH 11' },
  'premiere': { id: 11, name: 'BR: Premiere 1', display: 'CH 11' },
  'premiere 2': { id: 12, name: 'BR: PREMIERE 2', display: 'CH 12' },
  'premiere 3': { id: 13, name: 'BR: PREMIERE 3', display: 'CH 13' },
  'premiere 4': { id: 14, name: 'BR: PREMIERE 4', display: 'CH 14' },
  'premiere 5': { id: 15, name: 'BR: PREMIERE 5', display: 'CH 15' },
  'premiere 6': { id: 16, name: 'BR: PREMIERE 6', display: 'CH 16' },
  'premiere 7': { id: 17, name: 'BR: PREMIERE 7', display: 'CH 17' },
  'sportv': { id: 18, name: 'BR: SPORTV', display: 'CH 18' },
  'sportv 1': { id: 18, name: 'BR: SPORTV', display: 'CH 18' },
  'sportv 2': { id: 19, name: 'BR: SPORTV 2', display: 'CH 19' },
  'sportv 3': { id: 20, name: 'BR: SPORTV 3', display: 'CH 20' },
  'espn brazil': { id: 21, name: 'BR: ESPN', display: 'CH 21' },
  'espn brasil': { id: 21, name: 'BR: ESPN', display: 'CH 21' },
  'espn 2 br': { id: 22, name: 'BR: ESPN 2', display: 'CH 22' },
  'espn 4 br': { id: 23, name: 'BR: ESPN 4', display: 'CH 23' },
  'tnt hd': { id: 24, name: 'BR: TNT HD', display: 'CH 24' },
  'tnt brazil': { id: 24, name: 'BR: TNT HD', display: 'CH 24' },
  'tnt brasil': { id: 24, name: 'BR: TNT HD', display: 'CH 24' },
  'amazon prime 1': { id: 34, name: 'BR: AMAZON PRIME 1', display: 'CH 34' },
  'amazon prime': { id: 34, name: 'BR: AMAZON PRIME 1', display: 'CH 34' },
  'prime video': { id: 34, name: 'BR: AMAZON PRIME 1', display: 'CH 34' },
  'amazon prime 2': { id: 35, name: 'BR: AMAZON PRIME 2', display: 'CH 35' },

  // ARABIC BEIN SPORTS (AR)
  'bein sports 1': { id: 1, name: 'AR: BEIN SPORTS 1', display: 'CH 1' },
  'bein sports 2': { id: 2, name: 'AR: BEIN SPORTS 2', display: 'CH 2' },
  'bein sports 3': { id: 3, name: 'AR: BEIN SPORTS 3', display: 'CH 3' },
  'bein sports 4': { id: 4, name: 'AR: BEIN SPORTS 4', display: 'CH 4' },
  'bein sports 5': { id: 5, name: 'AR: BEIN SPORTS 5', display: 'CH 5' },
  'bein sports 6': { id: 6, name: 'AR: BEIN SPORTS 6', display: 'CH 6' },
  'alwan sport': { id: 7, name: 'AR: ALWAN SPORT', display: 'CH 7' },
  'thmanyah 1': { id: 8, name: 'THMANYAH 1', display: 'CH 8' },
  'thmanyah 2': { id: 9, name: 'THMANYAH 2', display: 'CH 9' },
  'thmanyah 3': { id: 10, name: 'THMANYAH 3', display: 'CH 10' },

  // PORTUGAL / DAZN (PT)
  'sport tv 1': { id: 25, name: 'PT: SPORT TV 1', display: 'CH 25' },
  'sport tv 2': { id: 26, name: 'PT: SPORT TV 2', display: 'CH 26' },
  'sport tv 3': { id: 27, name: 'PT: SPORT TV 3', display: 'CH 27' },
  'sport tv 4': { id: 28, name: 'PT: SPORT TV 4', display: 'CH 28' },
  'sport tv 5': { id: 29, name: 'PT: SPORT TV 5', display: 'CH 29' },
  'canal 11': { id: 30, name: 'PT: CANAL 11', display: 'CH 30' },
  'dazn 1': { id: 31, name: 'PT: DAZN 1', display: 'CH 31' },
  'dazn 2': { id: 32, name: 'PT: DAZN 2', display: 'CH 32' },
  'dazn 3': { id: 33, name: 'PT: DAZN 3', display: 'CH 33' },

  // YES SPORT
  'yes sport 1': { id: 36, name: 'YES SPORT 1', display: 'CH 36' },
  'yes sport 2': { id: 37, name: 'YES SPORT 2', display: 'CH 37' },
  'yes sport 3': { id: 38, name: 'YES SPORT 3', display: 'CH 38' },
  'yes sport 4': { id: 39, name: 'YES SPORT 4', display: 'CH 39' }
};

export function getPanelChannelInfo(channelName, countryCode = '') {
  if (!channelName) return null;
  const raw = String(channelName).trim();
  const norm = raw.toLowerCase().replace(/[^a-z0-9 ]/g, '').trim();
  const cLower = String(countryCode).toLowerCase();
  const isBra = cLower.includes('bra');
  const isArg = cLower.includes('arg');

  if (XUI_PANEL_CHANNELS[norm]) {
    if (norm === 'prime video' || norm === 'amazon prime') {
      if (isBra) return XUI_PANEL_CHANNELS[norm];
    } else if (norm === 'tnt sports' || norm === 'tnt sport') {
      return isBra ? XUI_PANEL_CHANNELS['tnt hd'] : XUI_PANEL_CHANNELS['tnt sports'];
    } else {
      return XUI_PANEL_CHANNELS[norm];
    }
  }

  if (norm.includes('tnt sports') || (norm.includes('tnt') && isArg)) {
    return XUI_PANEL_CHANNELS['tnt sports'];
  }
  if ((norm.includes('tnt') && isBra) || norm.includes('tnt hd')) {
    return XUI_PANEL_CHANNELS['tnt hd'];
  }

  if (norm.includes('espn premium')) return XUI_PANEL_CHANNELS['espn premium'];
  if (norm.includes('tyc')) return XUI_PANEL_CHANNELS['tyc sports'];
  if (norm.includes('fox sports 2')) return XUI_PANEL_CHANNELS['fox sports 2'];
  if (norm.includes('fox sports')) return XUI_PANEL_CHANNELS['fox sports 1'];
  if (norm.includes('directv 2') || norm.includes('dsports 2')) return XUI_PANEL_CHANNELS['directv sports 2'];
  if (norm.includes('directv') || norm.includes('dsports')) return XUI_PANEL_CHANNELS['directv sports 1'];

  if (norm.includes('espn 4')) return isBra ? XUI_PANEL_CHANNELS['espn 4 br'] : XUI_PANEL_CHANNELS['espn 4'];
  if (norm.includes('espn 3')) return XUI_PANEL_CHANNELS['espn 3'];
  if (norm.includes('espn 2')) return isBra ? XUI_PANEL_CHANNELS['espn 2 br'] : XUI_PANEL_CHANNELS['espn 2'];
  if (norm.includes('espn 1') || (norm === 'espn' && isArg) || (norm.includes('espn') && isArg && !norm.includes('premium'))) return XUI_PANEL_CHANNELS['espn 1'];
  if (norm.includes('espn') && isBra) return XUI_PANEL_CHANNELS['espn brazil'];

  if (norm.includes('premiere 7')) return XUI_PANEL_CHANNELS['premiere 7'];
  if (norm.includes('premiere 6')) return XUI_PANEL_CHANNELS['premiere 6'];
  if (norm.includes('premiere 5')) return XUI_PANEL_CHANNELS['premiere 5'];
  if (norm.includes('premiere 4')) return XUI_PANEL_CHANNELS['premiere 4'];
  if (norm.includes('premiere 3')) return XUI_PANEL_CHANNELS['premiere 3'];
  if (norm.includes('premiere 2')) return XUI_PANEL_CHANNELS['premiere 2'];
  if (norm.includes('premiere')) return XUI_PANEL_CHANNELS['premiere 1'];

  if (norm.includes('sportv 3')) return XUI_PANEL_CHANNELS['sportv 3'];
  if (norm.includes('sportv 2')) return XUI_PANEL_CHANNELS['sportv 2'];
  if (norm.includes('sportv')) return XUI_PANEL_CHANNELS['sportv'];

  if (isBra && norm.includes('prime 2')) return XUI_PANEL_CHANNELS['amazon prime 2'];
  if (isBra && (norm.includes('prime') || norm.includes('amazon'))) return XUI_PANEL_CHANNELS['amazon prime 1'];

  for (let i = 1; i <= 6; i++) {
    if (norm.includes('bein') && norm.includes(String(i))) return XUI_PANEL_CHANNELS[`bein sports ${i}`];
  }
  if (norm.includes('alwan')) return XUI_PANEL_CHANNELS['alwan sport'];
  for (let i = 1; i <= 3; i++) {
    if ((norm.includes('thmanyah') || norm.includes('thamanyah')) && norm.includes(String(i))) return XUI_PANEL_CHANNELS[`thmanyah ${i}`];
  }

  for (let i = 1; i <= 5; i++) {
    if ((norm.includes('sport tv') || norm.includes(`sporttv${i}`) || norm.includes(`sport tv${i}`)) && norm.includes(String(i))) {
      return XUI_PANEL_CHANNELS[`sport tv ${i}`];
    }
  }
  if (norm.includes('canal 11')) return XUI_PANEL_CHANNELS['canal 11'];

  const nonPtDazn = ['germany', 'belgium', 'italia', 'italy', 'spain', 'espana', 'france', 'canada', 'japan', 'austria', 'switzerland', 'uk'].some(x => norm.includes(x));
  if (!nonPtDazn) {
    for (let i = 1; i <= 3; i++) {
      if ((norm.includes('dazn') || norm.includes('eleven')) && norm.includes(String(i))) {
        return XUI_PANEL_CHANNELS[`dazn ${i}`];
      }
    }
  }

  for (let i = 1; i <= 4; i++) {
    if (norm.includes(`yes sport ${i}`) || norm === `sport ${i}` || norm === `sport ${i} israel`) {
      return XUI_PANEL_CHANNELS[`yes sport ${i}`];
    }
  }

  return null;
}

export function formatChannelPill(chanName, countryCode = '') {
  const info = getPanelChannelInfo(chanName, countryCode);
  const tagCls = (countryCode === 'arg') ? 'tag-arg' : ((countryCode === 'bra') ? 'tag-bra' : '');
  if (info) {
    const badge = `<span class="ch-panel-badge" title="Restream Channel #${info.id}: ${info.name}">${info.display}</span>`;
    return `<span class="channel-tag ${tagCls}">${badge}${chanName}</span>`;
  }
  return `<span class="channel-tag ${tagCls}">${chanName}</span>`;
}

export function getChannelsForMatch(leagueName, countryName) {
  const lg = (leagueName || '').toLowerCase();
  const cc = (countryName || '').toLowerCase();
  const full = `${cc} ${lg}`;

  if (full.includes('nations league') || lg.includes('nations league')) {
    return ['ESPN', 'Fox Sports', 'Star+', 'UEFA.tv'];
  } else if (full.includes('libertadores')) {
    return ['ESPN', 'Fox Sports', 'Star+', 'Globo'];
  } else if (full.includes('sudamericana')) {
    return ['ESPN 3', 'Star+', 'DSports', 'Paramount+'];
  } else if (full.includes('argentina') || cc.includes('arg') || lg.includes('liga profesional') || lg.includes('copa argentina')) {
    return ['ESPN Premium', 'TNT Sports', 'TyC Sports', 'Star+'];
  } else if (full.includes('brazil') || full.includes('brasil') || cc.includes('bra') || lg.includes('série a') || lg.includes('serie a') || lg.includes('paulista') || lg.includes('copa do brasil') || lg.includes('copa paulista')) {
    return ['Premiere', 'Globo', 'SporTV', 'CazéTV'];
  }
  return ['TNT Sports', 'ESPN Premium'];
}

export function calculateStatus(
  matchDt,
  started = false,
  finished = false,
  cancelled = false,
  scoreStr = null,
  liveTime = null,
  nowOverride = null
) {
  const cleanScore = (scoreStr && String(scoreStr).trim() && !['-', 'vs', 'undefined', 'null', 'None'].includes(String(scoreStr).trim()))
    ? String(scoreStr).trim()
    : null;

  const now = nowOverride instanceof Date ? nowOverride : new Date();
  const dt = matchDt ? ((matchDt instanceof Date) ? matchDt : new Date(matchDt)) : null;
  const hasValidDt = Boolean(dt && !isNaN(dt.getTime()));
  const diffSec = hasValidDt ? ((now.getTime() - dt.getTime()) / 1000) : null;

  // RULE 3 (CANCELLED / POSTPONED)
  if (cancelled) {
    return { text: 'CANCELLED', statusClass: 'status-cancelled', isLive: false, isSoon: false, isFinished: false };
  }

  // RULE 1 (FINISHED PRIORITY):
  // Never let a pre-match "0 - 0" or a match before kickoff falsely trigger FINISHED.
  const scoreImpliesFinished = Boolean(
    cleanScore &&
    !started &&
    cleanScore.replace(/\s+/g, '') !== '0-0' &&
    (diffSec === null || diffSec >= 0)
  );

  if (finished || scoreImpliesFinished) {
    const text = cleanScore ? `FINISHED (${cleanScore})` : 'FINISHED';
    return { text, statusClass: 'status-finished', isLive: false, isSoon: false, isFinished: true };
  }

  // RULE 2 (LIVE PRIORITY):
  if (started || (liveTime && String(liveTime).trim() && String(liveTime).trim() !== "0'")) {
    const minDisp = liveTime ? String(liveTime).trim() : 'LIVE';
    let text = (minDisp !== 'LIVE') ? `LIVE ${minDisp}` : 'LIVE';
    if (cleanScore) text += ` (${cleanScore})`;
    return { text, statusClass: 'status-live', isLive: true, isSoon: false, isFinished: false };
  }

  // RULE 4 (TIME-BASED FALLBACK):
  if (!hasValidDt) {
    return { text: 'SCHEDULED', statusClass: 'status-scheduled', isLive: false, isSoon: false, isFinished: false };
  }

  if (diffSec > 7200) {
    const text = cleanScore ? `FINISHED (${cleanScore})` : 'FINISHED';
    return { text, statusClass: 'status-finished', isLive: false, isSoon: false, isFinished: true };
  } else if (diffSec >= 0) {
    const elapsedMins = Math.max(1, Math.floor(diffSec / 60));
    let minDisp = `${elapsedMins}'`;
    if (liveTime && String(liveTime).trim() !== "0'") {
      minDisp = String(liveTime).trim();
    } else if (elapsedMins <= 45) {
      minDisp = `${elapsedMins}'`;
    } else if (elapsedMins <= 60) {
      minDisp = 'HT';
    } else if (elapsedMins <= 105) {
      minDisp = `${elapsedMins - 15}'`;
    } else {
      minDisp = "90+'";
    }
    let text = `LIVE ${minDisp}`;
    if (cleanScore) text += ` (${cleanScore})`;
    return { text, statusClass: 'status-live', isLive: true, isSoon: false, isFinished: false };
  } else if (-diffSec <= 3600) {
    const mins = Math.max(1, Math.floor(-diffSec / 60));
    return { text: `SOON (${mins}m)`, statusClass: 'status-soon', isLive: false, isSoon: true, isFinished: false };
  } else {
    return { text: 'SCHEDULED', statusClass: 'status-scheduled', isLive: false, isSoon: false, isFinished: false };
  }
}

export function formatMatchTimes(matchDt) {
  if (!matchDt || isNaN(matchDt.getTime())) {
    return { localTime: 'TBD', moroccoTime: 'TBD' };
  }
  const moroccoTime = matchDt.toLocaleTimeString('en-GB', {
    timeZone: 'UTC',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  });
  const localTime = matchDt.toLocaleTimeString('en-GB', {
    timeZone: 'America/Argentina/Buenos_Aires',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  });
  return { localTime, moroccoTime };
}

export function rewriteCdnImageUrl(url) {
  if (!url) return url;
  if (url.startsWith('./banners/') || url.startsWith('banners/') || url.startsWith('/banners/') || url.includes('aspijik07.github.io') || url.includes('/banners/')) {
    return url;
  }
  const bases = [
    'https://www.zerozero.com.ar', 'http://www.zerozero.com.ar',
    'https://zerozero.com.ar', 'http://zerozero.com.ar',
    'https://www.ogol.com.br', 'http://www.ogol.com.br',
    'https://ogol.com.br', 'http://ogol.com.br',
    'https://www.zerozero.pt', 'http://www.zerozero.pt',
    'https://zerozero.pt', 'http://zerozero.pt'
  ];
  for (const b of bases) {
    if (url.startsWith(b)) {
      return 'https://cdn-img.staticzz.com' + url.slice(b.length);
    }
  }
  return url;
}

export function calculateMoroccoTime(localTimeStr) {
  if (!localTimeStr || typeof localTimeStr !== 'string') return 'TBD';
  const clean = localTimeStr.trim();
  const match = clean.match(/^(\d{1,2}):(\d{2})$/);
  if (!match) return 'TBD';
  const h = parseInt(match[1], 10);
  const m = parseInt(match[2], 10);
  if (isNaN(h) || isNaN(m)) return 'TBD';
  const moroccoH = (h + 3) % 24;
  return `${String(moroccoH).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

export function isValidFixture(m, nowRef = new Date()) {
  if (!m || typeof m !== 'object') return false;

  const home = (m.home_team || '').trim();
  const away = (m.away_team || '').trim();
  const league = (m.league || m.league_name || '').trim();
  if (!home || !away || !league) return false;

  const invalidPlaceholders = new Set([
    'tbd', 'tba', 'home', 'away', 'unknown', 'n/a', 'na', 'none', 'null', '?', '--',
    'team a', 'team b', 'team 1', 'team 2', 'time a', 'time b', 'tbd vs tbd',
    'a determinar', 'por definir', 'indefinido'
  ]);

  const unconfirmedKeywords = [
    'tbd', 'tba', 'postponed', 'pospuesto', 'postergado', 'adiado', 'cancelled',
    'canceled', 'cancelado', 'suspended', 'suspenso', 'interrupted', 'abandoned',
    'delayed', 'retardado', 'aplazado', 'unconfirmed', 'sin confirmar',
    'por definir', 'a definir', 'indefinido'
  ];

  const homeLower = home.toLowerCase();
  const awayLower = away.toLowerCase();
  const leagueLower = league.toLowerCase();

  if (invalidPlaceholders.has(homeLower) || invalidPlaceholders.has(awayLower) || invalidPlaceholders.has(leagueLower)) {
    return false;
  }

  const hNorm = normalizeTeam(home);
  const aNorm = normalizeTeam(away);
  if (hNorm && aNorm && hNorm === aNorm) return false;
  if (leagueLower.includes('copa paulista')) return false;

  const statusText = (m.status_text || m.status || '').toLowerCase();
  const statusClass = (m.status_class || '').toLowerCase();
  for (const kw of unconfirmedKeywords) {
    if (statusText.includes(kw) || statusClass.includes(kw)) {
      return false;
    }
  }
  if (m.cancelled || m.postponed) return false;

  const timeCandidates = [m.local_time, m.morocco_time, m.start_time, m.time_str, m.time_val]
    .filter(t => typeof t === 'string' && t.trim().length > 0)
    .map(t => t.trim());

  if (!timeCandidates.length) return false;
  if (!timeCandidates.some(t => /^\d{1,2}:\d{2}$/.test(t))) return false;

  const todayStartUtc = new Date(Date.UTC(nowRef.getUTCFullYear(), nowRef.getUTCMonth(), nowRef.getUTCDate(), 0, 0, 0));
  const tomorrowEndUtc = new Date(todayStartUtc.getTime() + 2 * 86400000);
  const pad = n => String(n).padStart(2, '0');
  const todayStr = `${todayStartUtc.getUTCFullYear()}-${pad(todayStartUtc.getUTCMonth() + 1)}-${pad(todayStartUtc.getUTCDate())}`;
  const tomorrowDate = new Date(todayStartUtc.getTime() + 86400000);
  const tomorrowStr = `${tomorrowDate.getUTCFullYear()}-${pad(tomorrowDate.getUTCMonth() + 1)}-${pad(tomorrowDate.getUTCDate())}`;

  let matchDt = null;
  if (m.kickoff_utc) {
    const parsed = Date.parse(m.kickoff_utc);
    if (!isNaN(parsed)) matchDt = new Date(parsed);
  } else if (m.match_dt instanceof Date) {
    matchDt = m.match_dt;
  } else if (m.match_dt) {
    const parsed = Date.parse(m.match_dt);
    if (!isNaN(parsed)) matchDt = new Date(parsed);
  } else if (m.startTimestamp) {
    matchDt = new Date(Number(m.startTimestamp) * 1000);
  } else if (m.timestamp) {
    const ts = Number(m.timestamp);
    matchDt = new Date(ts > 1e11 ? ts : ts * 1000);
  }

  if (matchDt && !isNaN(matchDt.getTime())) {
    if (matchDt.getTime() < todayStartUtc.getTime() || matchDt.getTime() >= tomorrowEndUtc.getTime()) {
      return false;
    }
  } else {
    const matchDate = (m.match_date || m.date || '').trim();
    if (!matchDate || (matchDate !== todayStr && matchDate !== tomorrowStr)) {
      return false;
    }
  }

  const dayLabel = (m.day_label || m.day || '').toLowerCase();
  if (['yesterday', 'past', 'ontem', 'ayer', 'historico', 'anterior'].includes(dayLabel)) {
    return false;
  }

  return true;
}

export function generateBannerUrl(homeName, awayName) {
  const hNorm = normalizeTeam(homeName);
  const aNorm = normalizeTeam(awayName);
  return `./banners/${hNorm}_${aNorm}.jpg`;
}

function getUtcDateStr(d) {
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

function normalizeBrazilChannelName(raw) {
  const c = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!c) return '';
  const up = c.toUpperCase();
  if (up === 'PREMIERE' || up === 'PREMIERE 1') return 'Premiere';
  if (/^PREMIERE\s+(\d)$/.test(up)) return `Premiere ${up.match(/\d/)[0]}`;
  if (up === 'GLOBO' || up === 'TV GLOBO') return 'Globo';
  if (up === 'SPORTV') return 'SporTV';
  if (/^SPORTV\s*(\d)$/.test(up)) return `SporTV ${up.match(/\d/)[0]}`;
  if (up.includes('CAZÉTV') || up.includes('CAZETV')) return 'CazéTV';
  if (up === 'DISNEY+' || up.includes('DISNEY')) return 'Disney+';
  if (up.includes('PRIME VIDEO') || up.includes('AMAZON PRIME')) return 'Prime Video';
  if (up === 'ESPN') return 'ESPN Brasil';
  if (/^ESPN\s*(\d)$/.test(up)) return `ESPN ${up.match(/\d/)[0]}`;
  if (up === 'TNT' || up === 'TNT BRASIL') return 'TNT Brasil';
  if (up === 'MAX' || up === 'HBO MAX') return 'Max';
  if (up === 'PARAMOUNT+') return 'Paramount+';
  if (up === 'RECORD') return 'Record';
  if (up === 'BAND') return 'Band';
  if (up === 'YOUTUBE') return 'YouTube';
  return c;
}

function normalizeArgentinaChannelName(raw) {
  const c = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!c) return '';
  const up = c.toUpperCase();
  if (up.includes('TNT SPORTS')) return 'TNT Sports Argentina';
  if (up.includes('ESPN PREMIUM')) return 'ESPN Premium';
  if (up === 'HBO MAX' || up === 'MAX' || up.includes('MAX ARGENTINA')) return 'Max Argentina';
  if (up.includes('TYC SPORTS PLAY')) return 'TyC Sports Play';
  if (up.includes('TYC SPORTS')) return 'TyC Sports';
  if (up.includes('DISNEY')) return 'Disney+';
  if (up.includes('DIRECTV') || up.includes('DSPORTS 2')) return up.includes('2') ? 'DSports 2' : 'DSports';
  if (up.includes('FOX SPORTS 2')) return 'Fox Sports 2';
  if (up.includes('FOX SPORTS')) return 'Fox Sports Argentina';
  if (up === 'TV PUBLICA' || up === 'TV PÚBLICA') return 'TV Pública';
  if (up === 'TELEFE') return 'Telefe';
  if (up === 'ESPN') return 'ESPN Argentina';
  if (/^ESPN\s*(\d)$/.test(up)) return `ESPN ${up.match(/\d/)[0]}`;
  return c;
}

export async function fetchFutebolNaTvChannels(diagnostics = []) {
  const listings = [];
  const urls = [
    { url: 'https://www.futebolnatv.com.br/jogos-hoje/', label: 'FutebolNaTV (Hoje)' },
    { url: 'https://www.futebolnatv.com.br/jogos-amanha/', label: 'FutebolNaTV (Amanha)' }
  ];

  for (const entry of urls) {
    const t0 = Date.now();
    try {
      const res = await fetch(entry.url, {
        headers: {
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
          'Accept-Language': 'pt-BR,pt;q=0.9,en;q=0.8'
        },
        signal: AbortSignal.timeout(9000)
      });
      const durationMs = Date.now() - t0;
      if (!res.ok) {
        diagnostics.push({
          provider: entry.label,
          url: entry.url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: `HTTP ${res.status} ${res.statusText || ''}`.trim(),
          timestamp: new Date().toISOString()
        });
        continue;
      }

      const html = await res.text();
      const articles = [...html.matchAll(/<article class="match"([\s\S]*?)<\/article>/gi)];
      let pageCount = 0;
      for (const a of articles) {
        const block = a[1];
        const teams = [...block.matchAll(/class="m-name">([^<]+)</gi)].map(m => m[1].trim());
        if (teams.length < 2) continue;
        const chans = [...block.matchAll(/<div class="m-channels">([\s\S]*?)<\/div>/gi)]
          .flatMap(m => [...m[1].matchAll(/<b>([^<]+)<\/b>/gi)].map(b => normalizeBrazilChannelName(b[1])))
          .filter(Boolean);
        listings.push({
          home_team: teams[0],
          away_team: teams[1],
          channels: [...new Set(chans)],
          source: 'futebolnatv.com.br'
        });
        pageCount++;
      }

      diagnostics.push({
        provider: entry.label,
        url: entry.url,
        status: 'OK',
        httpStatus: res.status,
        count: pageCount,
        durationMs,
        error: null,
        timestamp: new Date().toISOString()
      });
    } catch (err) {
      diagnostics.push({
        provider: entry.label,
        url: entry.url,
        status: 'ERROR',
        httpStatus: 0,
        count: 0,
        durationMs: Date.now() - t0,
        error: err.message,
        timestamp: new Date().toISOString()
      });
    }
  }

  return listings;
}

function normalizeXuiIntlChannel(raw, countryHint = '') {
  const c = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!c) return '';
  const low = c.toLowerCase();
  const cHint = countryHint.toLowerCase();

  for (let i = 1; i <= 6; i++) {
    if (low.includes('bein') && low.includes(String(i))) return `beIN Sports ${i}`;
  }
  if (low.includes('alwan')) return 'Alwan Sport';
  for (let i = 1; i <= 3; i++) {
    if ((low.includes('thmanyah') || low.includes('thamanyah')) && low.includes(String(i))) return `Thmanyah ${i}`;
  }
  for (let i = 1; i <= 5; i++) {
    if (low.includes('sport tv') && low.includes(String(i))) return `Sport TV ${i}`;
  }
  if (low.includes('canal 11')) return 'Canal 11';
  if (cHint.includes('portugal') || (!['germany', 'belgium', 'italia', 'italy', 'spain', 'france', 'canada', 'japan'].some(x => low.includes(x)) && (low.includes('dazn') || low.includes('eleven')))) {
    for (let i = 1; i <= 3; i++) {
      if ((low.includes('dazn') || low.includes('eleven')) && low.includes(String(i))) return `DAZN ${i}`;
    }
  }
  if (cHint.includes('israel')) {
    for (let i = 1; i <= 4; i++) {
      if (new RegExp(`\\bsport\\s*${i}\\b`, 'i').test(low)) return `YES Sport ${i}`;
    }
  }
  return '';
}

function parseLiveSoccerTvInternationalTable(html) {
  const channelsArg = [];
  const channelsBra = [];
  const channelsXui = [];
  const rows = [...html.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/gi)];
  for (const r of rows) {
    const rowHtml = r[1];
    const tds = [...rowHtml.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/gi)].map(td => td[1].replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim());
    if (tds.length < 2) continue;
    const countryCol = tds[0].toLowerCase();
    const rawList = tds[1].split(',').map(x => x.trim()).filter(Boolean);

    if (countryCol.includes('argentina')) {
      for (const ch of rawList) {
        const norm = normalizeArgentinaChannelName(ch);
        if (norm) channelsArg.push(norm);
      }
    } else if (countryCol.includes('brazil') || countryCol.includes('brasil')) {
      for (const ch of rawList) {
        const norm = normalizeBrazilChannelName(ch);
        if (norm) channelsBra.push(norm);
      }
    } else if (/(algeria|egypt|morocco|qatar|saudi|tunisia|uae|jordan|kuwait|oman|bahrain|palestine|iraq|lebanon|syria|libya|middle east|arab|portugal|israel|international)/i.test(countryCol)) {
      for (const ch of rawList) {
        const norm = normalizeXuiIntlChannel(ch, countryCol);
        if (norm) channelsXui.push(norm);
      }
    }
  }
  return {
    channels_arg: [...new Set(channelsArg)],
    channels_bra: [...new Set(channelsBra)],
    channels_xui: [...new Set(channelsXui)]
  };
}

export async function fetchLiveSoccerTvArgChannels(targetMatches = [], diagnostics = []) {
  const listings = [];
  const seedUrls = [
    'https://www.livesoccertv.com/schedules/',
    'https://www.livesoccertv.com/competitions/argentina/primera-division/',
    'https://www.livesoccertv.com/competitions/argentina/copa-argentina/',
    'https://www.livesoccertv.com/competitions/spain/primera-division/',
    'https://www.livesoccertv.com/competitions/england/premier-league/',
    'https://www.livesoccertv.com/competitions/france/ligue-1/',
    'https://www.livesoccertv.com/competitions/international-clubs/uefa-champions-league/'
  ];

  const headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9,es;q=0.8',
    'Referer': 'https://www.google.com/'
  };

  let lastStatus = 0;
  let lastError = null;
  let workingPages = 0;
  const t0 = Date.now();
  const matchPageLinks = new Map();

  for (const url of seedUrls) {
    try {
      const res = await fetch(url, { headers, signal: AbortSignal.timeout(7000) });
      lastStatus = res.status;
      if (!res.ok) {
        lastError = res.status === 403
          ? 'HTTP 403 - Blocked by Cloudflare challenge on LiveSoccerTV'
          : `HTTP ${res.status} ${res.statusText || ''}`.trim();
        continue;
      }
      workingPages++;
      const html = await res.text();
      const rowChunks = [...html.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/gi)];
      for (const rc of rowChunks) {
        const rowHtml = rc[1];
        const linkM = rowHtml.match(/href="(\/match\/([a-z0-9-]+)-vs-([a-z0-9-]+)\/[^"]+)"/i);
        if (!linkM) continue;
        const href = `https://www.livesoccertv.com${linkM[1].split('#')[0]}`;
        const homeGuess = linkM[2].replace(/-/g, ' ');
        const awayGuess = linkM[3].replace(/-/g, ' ');
        const isTarget = targetMatches.some(m => matchFixtureTeams(m.home_team, m.away_team, homeGuess, awayGuess));
        if (!isTarget) continue;

        const inlineXui = [...rowHtml.matchAll(/<a href="\/channels\/[^"]+"[^>]*>([^<]+)<\/a>/gi)]
          .map(ch => normalizeXuiIntlChannel(ch[1]))
          .filter(Boolean);

        if (!matchPageLinks.has(href)) {
          matchPageLinks.set(href, { href, home: homeGuess, away: awayGuess, inlineXui: [...new Set(inlineXui)] });
        }
      }
    } catch (err) {
      lastError = err.message;
    }
  }

  for (const entry of matchPageLinks.values()) {
    let pushed = false;
    try {
      const r = await fetch(entry.href, { headers, signal: AbortSignal.timeout(5000) });
      if (r.ok) {
        const html = await r.text();
        const parsed = parseLiveSoccerTvInternationalTable(html);
        const mergedXui = [...new Set([...parsed.channels_xui, ...entry.inlineXui])];
        if (parsed.channels_arg.length > 0 || parsed.channels_bra.length > 0 || mergedXui.length > 0) {
          listings.push({
            home_team: entry.home,
            away_team: entry.away,
            channels: parsed.channels_arg,
            channels_arg: parsed.channels_arg,
            channels_bra: parsed.channels_bra,
            channels_xui: mergedXui,
            source: 'livesoccertv.com',
            match_url: entry.href
          });
          pushed = true;
        }
      }
    } catch {}
    if (!pushed && entry.inlineXui.length > 0) {
      listings.push({
        home_team: entry.home,
        away_team: entry.away,
        channels: [],
        channels_arg: [],
        channels_bra: [],
        channels_xui: entry.inlineXui,
        source: 'livesoccertv.com',
        match_url: entry.href
      });
    }
  }

  diagnostics.push({
    provider: 'LiveSoccerTV (Schedules & /match/)',
    url: 'https://www.livesoccertv.com/schedules/',
    status: workingPages > 0 ? 'OK' : 'ERROR',
    httpStatus: lastStatus || 0,
    count: listings.length,
    durationMs: Date.now() - t0,
    error: workingPages > 0 ? null : (lastError || 'Blocked or unreachable'),
    timestamp: new Date().toISOString()
  });

  return listings;
}

export async function fetchPromiedosArgChannels(diagnostics = []) {
  const listings = [];
  const t0 = Date.now();
  const url = 'https://www.promiedos.com.ar/';
  try {
    const res = await fetch(url, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'Accept-Language': 'es-AR,es;q=0.9,en;q=0.8'
      },
      signal: AbortSignal.timeout(8000)
    });
    const durationMs = Date.now() - t0;
    if (!res.ok) {
      diagnostics.push({
        provider: 'Promiedos TV Agenda (ARG)',
        url,
        status: 'ERROR',
        httpStatus: res.status,
        count: 0,
        durationMs,
        error: `HTTP ${res.status}`,
        timestamp: new Date().toISOString()
      });
      return listings;
    }

    const html = await res.text();
    const nextM = html.match(/id="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/i);
    if (nextM) {
      const data = JSON.parse(nextM[1]);
      const leagues = data?.props?.pageProps?.data?.leagues || [];
      for (const lg of leagues) {
        for (const g of (lg.games || [])) {
          const teams = (g.teams || []).map(t => (t.name || t.short_name || '').trim()).filter(Boolean);
          if (teams.length < 2) continue;
          const chans = (g.tv_networks || [])
            .map(n => normalizeArgentinaChannelName(n.name || ''))
            .filter(c => c && c.toUpperCase() !== 'DGO' && c.toUpperCase() !== 'LPF PREMIUM');
          if (chans.length > 0) {
            listings.push({
              home_team: teams[0],
              away_team: teams[1],
              channels: [...new Set(chans)],
              source: 'promiedos.com.ar'
            });
          }
        }
      }
    }

    diagnostics.push({
      provider: 'Promiedos TV Agenda (ARG)',
      url,
      status: 'OK',
      httpStatus: res.status,
      count: listings.length,
      durationMs,
      error: null,
      timestamp: new Date().toISOString()
    });
  } catch (err) {
    diagnostics.push({
      provider: 'Promiedos TV Agenda (ARG)',
      url,
      status: 'ERROR',
      httpStatus: 0,
      count: 0,
      durationMs: Date.now() - t0,
      error: err.message,
      timestamp: new Date().toISOString()
    });
  }
  return listings;
}

export async function fetchTycSportsArgChannels(diagnostics = []) {
  const listings = [];
  const urls = [
    { url: 'https://www.tycsports.com/agenda-deportiva-hoy.html', label: 'TyC Sports Agenda (ARG Hoje)' }
  ];

  for (const entry of urls) {
    const t0 = Date.now();
    try {
      const res = await fetch(entry.url, {
        headers: {
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
          'Accept-Language': 'es-AR,es;q=0.9,en;q=0.8'
        },
        signal: AbortSignal.timeout(9000)
      });
      const durationMs = Date.now() - t0;
      if (!res.ok) {
        diagnostics.push({
          provider: entry.label,
          url: entry.url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: `HTTP ${res.status}`,
          timestamp: new Date().toISOString()
        });
        continue;
      }

      const html = await res.text();
      const blocks = [...html.matchAll(/<div class="item_agenda[\s\S]*?(?=<div class="item_agenda|<\/section>|$)/gi)];
      let pageCount = 0;
      for (const b of blocks) {
        const blockHtml = b[0];
        const titleM = blockHtml.match(/<h3>([\s\S]*?)<\/h3>/i);
        if (!titleM) continue;
        const cleanTitle = titleM[1].replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
        const vsParts = cleanTitle.split(/\s+(?:vs|VS|v)\s+/);
        if (vsParts.length !== 2) continue;

        const chans = [...blockHtml.matchAll(/<div class="text-channels-agenda">([\s\S]*?)<\/div>/gi)]
          .flatMap(m => [...m[1].matchAll(/<span>([^<]+)<\/span>/gi)].map(s => normalizeArgentinaChannelName(s[1])))
          .filter(Boolean);

        if (chans.length > 0) {
          listings.push({
            home_team: vsParts[0].trim(),
            away_team: vsParts[1].trim(),
            channels: [...new Set(chans)],
            source: 'tycsports.com'
          });
          pageCount++;
        }
      }

      diagnostics.push({
        provider: entry.label,
        url: entry.url,
        status: 'OK',
        httpStatus: res.status,
        count: pageCount,
        durationMs,
        error: null,
        timestamp: new Date().toISOString()
      });
    } catch (err) {
      diagnostics.push({
        provider: entry.label,
        url: entry.url,
        status: 'ERROR',
        httpStatus: 0,
        count: 0,
        durationMs: Date.now() - t0,
        error: err.message,
        timestamp: new Date().toISOString()
      });
    }
  }

  return listings;
}

export async function fetchEspnMatches(nowRef, diagnostics = []) {
  const matches = [];
  const todayStr = getUtcDateStr(nowRef);
  const tomorrowDate = new Date(nowRef.getTime() + 86400000);
  const tomorrowStr = getUtcDateStr(tomorrowDate);
  const yesterdayDate = new Date(nowRef.getTime() - 86400000);

  const dateQueries = [
    yesterdayDate,
    nowRef,
    tomorrowDate
  ].map(d => {
    const yyyy = d.getUTCFullYear();
    const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
    const dd = String(d.getUTCDate()).padStart(2, '0');
    return `${yyyy}${mm}${dd}`;
  });

  for (const cfg of ESPN_LEAGUES) {
    const t0 = Date.now();
    const seenEventIds = new Set();
    const allEvents = [];
    let lastHttpStatus = 200;
    let errorMsg = null;
    const baseEndpoint = `https://site.api.espn.com/apis/site/v2/sports/soccer/${cfg.slug}/scoreboard`;

    try {
      const urlsToFetch = [baseEndpoint, ...dateQueries.map(dq => `${baseEndpoint}?dates=${dq}`)];
      const responses = await Promise.all(
        urlsToFetch.map(async u => {
          const r = await fetch(u, {
            headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' },
            signal: AbortSignal.timeout(9000)
          });
          return { url: u, res: r };
        })
      );

      for (const { res } of responses) {
        if (!res.ok) {
          lastHttpStatus = res.status;
          errorMsg = `HTTP ${res.status} from ESPN (${cfg.slug})`;
          continue;
        }
        const data = await res.json();
        for (const ev of (data.events || [])) {
          if (ev.id && !seenEventIds.has(ev.id)) {
            seenEventIds.add(ev.id);
            allEvents.push(ev);
          }
        }
      }

      let matchedCount = 0;
      for (const ev of allEvents) {
        const matchDt = ev.date ? new Date(ev.date) : null;
        if (!matchDt || isNaN(matchDt.getTime())) continue;

        const matchUtcDate = getUtcDateStr(matchDt);
        if (matchUtcDate !== todayStr && matchUtcDate !== tomorrowStr) continue;

        const dayLabel = matchUtcDate === todayStr ? 'today' : 'tomorrow';
        const comp = (ev.competitions && ev.competitions[0]) || {};
        const competitors = comp.competitors || [];
        const homeComp = competitors.find(c => c.homeAway === 'home') || competitors[0] || {};
        const awayComp = competitors.find(c => c.homeAway === 'away') || competitors[1] || {};

        const homeName = homeComp.team?.displayName || homeComp.team?.shortDisplayName || homeComp.team?.name || '';
        const awayName = awayComp.team?.displayName || awayComp.team?.shortDisplayName || awayComp.team?.name || '';
        if (!homeName || !awayName) continue;

        const homeLogo = homeComp.team?.logo || '';
        const awayLogo = awayComp.team?.logo || '';

        const st = comp.status || {};
        const stType = st.type || {};
        const state = String(stType.state || '').toLowerCase();
        const typeName = String(stType.name || '').toLowerCase();

        const cancelled = typeName.includes('postponed') || typeName.includes('canceled') || typeName.includes('cancelled');
        const finished = state === 'post' || Boolean(stType.completed);
        const started = state === 'in';

        // CRITICAL: ESPN sends score="0" before kickoff (state === 'pre').
        // Only populate scoreStr when match is in progress or finished!
        const hasRealScore = (started || finished) && homeComp.score != null && awayComp.score != null;
        const scoreStr = hasRealScore ? `${homeComp.score} - ${awayComp.score}` : null;
        const liveTime = started ? (st.displayClock || stType.shortDetail || 'LIVE') : null;

        const calc = calculateStatus(matchDt, started, finished, cancelled, scoreStr, liveTime, nowRef);
        const { localTime, moroccoTime } = formatMatchTimes(matchDt);

        const espnBroadcasts = (comp.broadcasts || [])
          .flatMap(b => Array.isArray(b.names) ? b.names : [])
          .filter(Boolean);

        const { badgeClass, cleanLeague, cleanCountry } = getLeagueBadgeInfo(cfg.league, cfg.country);
        const cat = getCategorizedChannels(
          cleanLeague,
          cleanCountry,
          cleanCountry === 'Argentina' && espnBroadcasts.length ? espnBroadcasts : null,
          cleanCountry === 'Brazil' && espnBroadcasts.length ? espnBroadcasts : null
        );
        const isEuropeanDomesticOrUcl = ['Spain', 'England', 'France', 'Europe'].includes(cleanCountry);
        const initialChannels = isEuropeanDomesticOrUcl
          ? [...new Set(espnBroadcasts)]
          : [...cat.channels_arg, ...cat.channels_bra];

        const fixtureItem = {
          day: dayLabel,
          day_label: dayLabel === 'today' ? 'Today' : 'Tomorrow',
          match_date: matchUtcDate,
          league: cleanLeague,
          country: cleanCountry,
          badge_class: badgeClass,
          home_team: homeName,
          away_team: awayName,
          home_logo: homeLogo,
          away_logo: awayLogo,
          local_time: localTime,
          morocco_time: moroccoTime,
          status: calc.text,
          status_text: calc.text,
          status_class: calc.statusClass,
          is_live: calc.isLive,
          live_minute: liveTime || (calc.isFinished ? 'FT' : null),
          score: scoreStr,
          kickoff_utc: matchDt.toISOString(),
          is_shared_league: cat.is_shared_league,
          channels_arg: cat.channels_arg,
          channels_bra: cat.channels_bra,
          channels: initialChannels,
          banner_url: generateBannerUrl(homeName, awayName),
          banner_title: `${homeName} vs ${awayName}`,
          banner_source_site: 'github.io',
          has_scraped_banner: true,
          source: `espn:${cfg.slug}`,
          match_dt: matchDt
        };

        if (isValidFixture(fixtureItem, nowRef)) {
          matches.push(fixtureItem);
          matchedCount++;
        }
      }

      diagnostics.push({
        provider: `ESPN: ${cfg.league}`,
        url: baseEndpoint,
        status: lastHttpStatus >= 200 && lastHttpStatus < 300 ? 'OK' : 'ERROR',
        httpStatus: lastHttpStatus,
        count: matchedCount,
        rawEvents: allEvents.length,
        durationMs: Date.now() - t0,
        error: lastHttpStatus >= 200 && lastHttpStatus < 300 ? null : errorMsg,
        timestamp: new Date().toISOString()
      });
    } catch (err) {
      diagnostics.push({
        provider: `ESPN: ${cfg.league}`,
        url: baseEndpoint,
        status: 'ERROR',
        httpStatus: 0,
        count: 0,
        rawEvents: 0,
        durationMs: Date.now() - t0,
        error: err.message,
        timestamp: new Date().toISOString()
      });
    }
  }

  return matches;
}

export async function fetchFotmobMatches(targetDate, dayLabel, diagnostics = null) {
  const matches = [];
  const yyyy = targetDate.getUTCFullYear();
  const mm = String(targetDate.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(targetDate.getUTCDate()).padStart(2, '0');
  const dateFotmob = `${yyyy}${mm}${dd}`;
  const url = `https://www.fotmob.com/api/data/matches?date=${dateFotmob}`;
  const t0 = Date.now();

  try {
    const res = await fetch(url, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://www.fotmob.com/'
      },
      signal: AbortSignal.timeout(8000)
    });
    const durationMs = Date.now() - t0;

    if (!res.ok) {
      if (diagnostics) {
        diagnostics.push({
          provider: `Fotmob (${dayLabel})`,
          url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: `HTTP ${res.status} - API auth/turnstile required`,
          timestamp: new Date().toISOString()
        });
      }
      return matches;
    }

    const data = await res.json();
    if (!data || !Array.isArray(data.leagues)) {
      if (diagnostics) {
        diagnostics.push({
          provider: `Fotmob (${dayLabel})`,
          url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: 'Invalid JSON schema (missing leagues array)',
          timestamp: new Date().toISOString()
        });
      }
      return matches;
    }

    for (const lg of data.leagues) {
      const lgName = lg.name || '';
      const lgCcode = lg.ccode || '';

      if (isTargetMatch(lgName, lgCcode)) {
        const { badgeClass, cleanLeague, cleanCountry } = getLeagueBadgeInfo(lgName, lgCcode);

        for (const m of (lg.matches || [])) {
          const st = m.status || {};
          const utcTime = st.utcTime;
          const matchDt = utcTime ? new Date(utcTime) : null;

          const { localTime, moroccoTime: mTime } = formatMatchTimes(matchDt);

          const started = Boolean(st.started);
          const reasonShort = (st.reason && typeof st.reason === 'object') ? st.reason.short : (st.reason || '');
          const finished = Boolean(st.finished) || (reasonShort === 'FT');
          const cancelled = Boolean(st.cancelled) || (typeof st.statusStr === 'string' && st.statusStr.toLowerCase().includes('postpon'));
          const scoreStr = (started || finished) ? (st.scoreStr || null) : null;
          const liveTime = typeof st.liveTime === 'object' && st.liveTime ? st.liveTime.short : null;

          const calc = calculateStatus(matchDt, started, finished, cancelled, scoreStr, liveTime);

          const home = m.home || {};
          const away = m.away || {};
          const homeName = home.name || 'Home';
          const awayName = away.name || 'Away';
          const homeId = home.id;
          const awayId = away.id;

          const homeLogo = homeId ? `https://images.fotmob.com/image_resources/logo/teamlogo/${homeId}.png` : '';
          const awayLogo = awayId ? `https://images.fotmob.com/image_resources/logo/teamlogo/${awayId}.png` : '';

          const cat = getCategorizedChannels(cleanLeague, cleanCountry);
          const fixtureItem = {
            day: dayLabel,
            day_label: dayLabel === 'today' ? 'Today' : 'Tomorrow',
            match_date: `${yyyy}-${mm}-${dd}`,
            league: cleanLeague,
            country: cleanCountry,
            badge_class: badgeClass,
            home_team: homeName,
            away_team: awayName,
            home_logo: homeLogo,
            away_logo: awayLogo,
            local_time: localTime,
            morocco_time: mTime,
            status: calc.text,
            status_text: calc.text,
            status_class: calc.statusClass,
            is_live: calc.isLive,
            live_minute: liveTime || (calc.isFinished ? 'FT' : null),
            score: scoreStr,
            kickoff_utc: matchDt ? matchDt.toISOString() : null,
            is_shared_league: cat.is_shared_league,
            channels_arg: cat.channels_arg,
            channels_bra: cat.channels_bra,
            channels: (cat.channels_arg.length > 0 || cat.channels_bra.length > 0) ? [...cat.channels_arg, ...cat.channels_bra] : getChannelsForMatch(cleanLeague, cleanCountry),
            banner_url: generateBannerUrl(homeName, awayName),
            banner_title: `${homeName} vs ${awayName}`,
            banner_source_site: 'github.io',
            has_scraped_banner: true,
            source: 'fotmob',
            match_dt: matchDt
          };

          if (isValidFixture(fixtureItem)) {
            matches.push(fixtureItem);
          }
        }
      }
    }

    if (diagnostics) {
      diagnostics.push({
        provider: `Fotmob (${dayLabel})`,
        url,
        status: 'OK',
        httpStatus: res.status,
        count: matches.length,
        durationMs,
        error: null,
        timestamp: new Date().toISOString()
      });
    }
  } catch (err) {
    if (diagnostics) {
      diagnostics.push({
        provider: `Fotmob (${dayLabel})`,
        url,
        status: 'ERROR',
        httpStatus: 0,
        count: 0,
        durationMs: Date.now() - t0,
        error: err.message,
        timestamp: new Date().toISOString()
      });
    }
  }

  return matches;
}

export async function fetchSofascoreMatches(targetDate, dayLabel, diagnostics = null) {
  const matches = [];
  const yyyy = targetDate.getUTCFullYear();
  const mm = String(targetDate.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(targetDate.getUTCDate()).padStart(2, '0');
  const dateIso = `${yyyy}-${mm}-${dd}`;
  const url = `https://api.sofascore.com/api/v1/sport/football/scheduled-events/${dateIso}`;
  const t0 = Date.now();

  try {
    const res = await fetch(url, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': '*/*',
        'Referer': 'https://www.sofascore.com/'
      },
      signal: AbortSignal.timeout(8000)
    });
    const durationMs = Date.now() - t0;

    if (!res.ok) {
      if (diagnostics) {
        diagnostics.push({
          provider: `Sofascore (${dayLabel})`,
          url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: `HTTP ${res.status} - Blocked by Cloudflare/WAF`,
          timestamp: new Date().toISOString()
        });
      }
      return matches;
    }

    const data = await res.json();
    if (!data || !Array.isArray(data.events)) {
      if (diagnostics) {
        diagnostics.push({
          provider: `Sofascore (${dayLabel})`,
          url,
          status: 'ERROR',
          httpStatus: res.status,
          count: 0,
          durationMs,
          error: 'Invalid JSON schema (missing events array)',
          timestamp: new Date().toISOString()
        });
      }
      return matches;
    }

    for (const ev of data.events) {
      const tournament = ev.tournament || {};
      const tName = tournament.name || '';
      const catName = tournament.category ? tournament.category.name : '';

      if (isTargetMatch(tName, catName)) {
        const { badgeClass, cleanLeague, cleanCountry } = getLeagueBadgeInfo(tName, catName);
        const ts = ev.startTimestamp;
        const matchDt = ts ? new Date(ts * 1000) : null;
        const { localTime, moroccoTime: mTime } = formatMatchTimes(matchDt);

        const stObj = ev.status || {};
        const stType = stObj.type || '';
        const finished = (stType === 'finished');
        const started = (stType === 'inprogress');
        const cancelled = (stType === 'canceled');

        const hScore = ev.homeScore ? ev.homeScore.current : null;
        const aScore = ev.awayScore ? ev.awayScore.current : null;
        const scoreStr = ((started || finished) && hScore != null && aScore != null) ? `${hScore} - ${aScore}` : null;

        const calc = calculateStatus(matchDt, started, finished, cancelled, scoreStr);

        const homeTeam = ev.homeTeam || {};
        const awayTeam = ev.awayTeam || {};
        const homeName = homeTeam.name || 'Home';
        const awayName = awayTeam.name || 'Away';
        const homeId = homeTeam.id;
        const awayId = awayTeam.id;

        const homeLogo = homeId ? `https://api.sofascore.app/api/v1/team/${homeId}/image` : '';
        const awayLogo = awayId ? `https://api.sofascore.app/api/v1/team/${awayId}/image` : '';

        const cat = getCategorizedChannels(cleanLeague, cleanCountry);
        const fixtureItem = {
          day: dayLabel,
          day_label: dayLabel === 'today' ? 'Today' : 'Tomorrow',
          match_date: `${yyyy}-${mm}-${dd}`,
          league: cleanLeague,
          country: cleanCountry,
          badge_class: badgeClass,
          home_team: homeName,
          away_team: awayName,
          home_logo: homeLogo,
          away_logo: awayLogo,
          local_time: localTime,
          morocco_time: mTime,
          status: calc.text,
          status_text: calc.text,
          status_class: calc.statusClass,
          is_live: calc.isLive,
          live_minute: calc.isFinished ? 'FT' : null,
          score: scoreStr,
          kickoff_utc: matchDt ? matchDt.toISOString() : null,
          is_shared_league: cat.is_shared_league,
          channels_arg: cat.channels_arg,
          channels_bra: cat.channels_bra,
          channels: (cat.channels_arg.length > 0 || cat.channels_bra.length > 0) ? [...cat.channels_arg, ...cat.channels_bra] : getChannelsForMatch(cleanLeague, cleanCountry),
          banner_url: generateBannerUrl(homeName, awayName),
          banner_title: `${homeName} vs ${awayName}`,
          banner_source_site: 'github.io',
          has_scraped_banner: true,
          source: 'sofascore',
          match_dt: matchDt
        };

        if (isValidFixture(fixtureItem)) {
          matches.push(fixtureItem);
        }
      }
    }

    if (diagnostics) {
      diagnostics.push({
        provider: `Sofascore (${dayLabel})`,
        url,
        status: 'OK',
        httpStatus: res.status,
        count: matches.length,
        durationMs,
        error: null,
        timestamp: new Date().toISOString()
      });
    }
  } catch (err) {
    if (diagnostics) {
      diagnostics.push({
        provider: `Sofascore (${dayLabel})`,
        url,
        status: 'ERROR',
        httpStatus: 0,
        count: 0,
        durationMs: Date.now() - t0,
        error: err.message,
        timestamp: new Date().toISOString()
      });
    }
  }

  return matches;
}

export function loadDiagnostics() {
  const diagPath = path.join(__dirname, 'diagnostics_log.json');
  if (fs.existsSync(diagPath)) {
    try {
      return JSON.parse(fs.readFileSync(diagPath, 'utf8'));
    } catch (e) {
      return { last_run: null, overall_health: 'UNKNOWN', providers: [], history: [] };
    }
  }
  return { last_run: null, overall_health: 'UNKNOWN', providers: [], history: [] };
}

function saveDiagnostics(runReport) {
  const diagPath = path.join(__dirname, 'diagnostics_log.json');
  let existing = loadDiagnostics();
  const history = Array.isArray(existing.history) ? existing.history : [];
  history.unshift({
    timestamp: runReport.last_run,
    overall_health: runReport.overall_health,
    total_matches: runReport.total_matches,
    working_sources: runReport.working_sources,
    failing_sources: runReport.failing_sources,
    summary: runReport.summary
  });

  const payload = {
    last_run: runReport.last_run,
    overall_health: runReport.overall_health,
    total_matches: runReport.total_matches,
    working_sources: runReport.working_sources,
    failing_sources: runReport.failing_sources,
    summary: runReport.summary,
    providers: runReport.providers,
    history: history.slice(0, 40)
  };

  try {
    fs.writeFileSync(diagPath, JSON.stringify(payload, null, 2), 'utf8');
    const distDiagPath = path.join(__dirname, 'dist', 'diagnostics_log.json');
    if (fs.existsSync(path.dirname(distDiagPath))) {
      fs.writeFileSync(distDiagPath, JSON.stringify(payload, null, 2), 'utf8');
    }
  } catch (err) {
    console.warn('Could not save diagnostics_log.json:', err.message);
  }
  return payload;
}

export function loadCachedMatches() {
  const matchesPath = path.join(__dirname, 'matches.json');
  if (fs.existsSync(matchesPath)) {
    try {
      const raw = fs.readFileSync(matchesPath, 'utf8');
      const parsed = JSON.parse(raw);
      const list = parsed.matches || [...(parsed.today || []), ...(parsed.tomorrow || [])];
      const nowRef = new Date();
      return list.map(item => {
        const rawDay = String(item.day || item.day_label || 'Today').toLowerCase();
        const day = (rawDay === 'tomorrow' || rawDay === 'amanha' || rawDay === 'mañana') ? 'tomorrow' : 'today';
        const stText = (item.status_text || item.status || 'SCHEDULED');
        const cleanStText = (stText.toUpperCase() === 'UNDEFINED' || !stText) ? 'SCHEDULED' : stText;
        const stClass = item.status_class || (cleanStText.includes('LIVE') ? 'status-live' : (cleanStText.includes('SOON') ? 'status-soon' : (cleanStText.includes('FINISHED') ? 'status-finished' : 'status-scheduled')));

        const localTime = item.local_time || 'TBD';
        const moroccoTime = item.morocco_time || calculateMoroccoTime(localTime);
        const cat = getCategorizedChannels(item.league, item.country, item.channels_arg, item.channels_bra);

        return {
          day,
          day_label: day === 'tomorrow' ? 'Tomorrow' : 'Today',
          match_date: item.match_date,
          kickoff_utc: item.kickoff_utc || null,
          league: item.league || 'Liga Profesional',
          country: item.country || 'Argentina',
          badge_class: item.badge_class || getLeagueBadgeInfo(item.league, item.country).badgeClass,
          home_team: item.home_team || '',
          away_team: item.away_team || '',
          home_logo: item.home_logo || '',
          away_logo: item.away_logo || '',
          local_time: localTime,
          morocco_time: moroccoTime,
          status: cleanStText,
          status_text: cleanStText,
          status_class: stClass,
          is_live: Boolean(item.is_live),
          live_minute: item.live_minute || null,
          score: item.score || null,
          is_shared_league: cat.is_shared_league,
          channels_arg: cat.channels_arg,
          channels_bra: cat.channels_bra,
          channels_xui: item.channels_xui || [],
          channels: (item.channels && item.channels.length > 0) ? item.channels : (item.all_unique_channels || [...(item.channels_xui || []), ...cat.channels_arg, ...cat.channels_bra]),
          banner_url: rewriteCdnImageUrl(item.banner_url || generateBannerUrl(item.home_team, item.away_team)),
          banner_title: item.banner_title || `${item.home_team} vs ${item.away_team}`,
          banner_source_site: item.banner_source_site || 'github.io',
          has_scraped_banner: item.has_scraped_banner ?? true,
          source: item.source || 'cache'
        };
      }).filter(m => isValidFixture(m, nowRef));
    } catch (e) {
      console.warn('Error reading matches.json:', e);
    }
  }
  return [];
}

export async function fetchAllMatches() {
  const now = new Date();
  const tomorrow = new Date(now.getTime() + 86400000);
  const diagnostics = [];

  const [
    fmToday,
    fmTomorrow,
    ssToday,
    ssTomorrow,
    espnMatches,
    futebolNaTvListings,
    tycArgListings,
    promiedosArgListings
  ] = await Promise.all([
    fetchFotmobMatches(now, 'today', diagnostics),
    fetchFotmobMatches(tomorrow, 'tomorrow', diagnostics),
    fetchSofascoreMatches(now, 'today', diagnostics),
    fetchSofascoreMatches(tomorrow, 'tomorrow', diagnostics),
    fetchEspnMatches(now, diagnostics),
    fetchFutebolNaTvChannels(diagnostics),
    fetchTycSportsArgChannels(diagnostics),
    fetchPromiedosArgChannels(diagnostics)
  ]);

  const combinedMatches = [...fmToday, ...fmTomorrow, ...ssToday, ...ssTomorrow, ...espnMatches];

  // Probe LiveSoccerTV specifically for Argentina, Brazil, MENA/PT/IL XUI & European target matches
  const liveSoccerTvListings = await fetchLiveSoccerTvArgChannels(combinedMatches, diagnostics);

  // Enrich with strictly real scraped channels:
  // - Brazil (channels_bra): from FutebolNaTV + LiveSoccerTV
  // - Argentina (channels_arg): from LiveSoccerTV + TyC Sports Agenda + Promiedos
  // - International XUI (channels_xui): beIN Sports AR, Sport TV PT, DAZN PT, YES Sport IL from LiveSoccerTV
  for (const m of combinedMatches) {
    const isEuroClub = isEuroClubTournament(m.league, m.country);
    const isBraEligible = m.country === 'Brazil' || m.is_shared_league || isEuroClub;
    const isArgEligible = m.country === 'Argentina' || m.is_shared_league || isEuroClub;

    if (isBraEligible) {
      const braSet = new Set(m.channels_bra || []);
      for (const tv of futebolNaTvListings) {
        if (matchFixtureTeams(m.home_team, m.away_team, tv.home_team, tv.away_team) && tv.channels.length > 0) {
          for (const ch of tv.channels) braSet.add(ch);
          m.bra_channel_source = tv.source || 'futebolnatv.com.br';
          break;
        }
      }
      if (braSet.size > 0) m.channels_bra = [...braSet];
    }

    if (isArgEligible) {
      const argSet = new Set(m.channels_arg || []);
      for (const lstv of liveSoccerTvListings) {
        if (matchFixtureTeams(m.home_team, m.away_team, lstv.home_team, lstv.away_team)) {
          for (const ch of (lstv.channels_arg || lstv.channels || [])) argSet.add(ch);
          if ((lstv.channels_arg || lstv.channels || []).length > 0) m.arg_channel_source = lstv.source || 'livesoccertv.com';
        }
      }
      for (const tyc of tycArgListings) {
        if (matchFixtureTeams(m.home_team, m.away_team, tyc.home_team, tyc.away_team) && tyc.channels.length > 0) {
          for (const ch of tyc.channels) {
            if (ch && ch.toUpperCase() !== 'DGO') argSet.add(ch);
          }
          if (!m.arg_channel_source) m.arg_channel_source = tyc.source || 'tycsports.com';
        }
      }
      for (const pr of promiedosArgListings) {
        if (matchFixtureTeams(m.home_team, m.away_team, pr.home_team, pr.away_team) && pr.channels.length > 0) {
          for (const ch of pr.channels) argSet.add(ch);
          if (!m.arg_channel_source) m.arg_channel_source = pr.source || 'promiedos.com.ar';
        }
      }
      if (argSet.size > 0) m.channels_arg = [...argSet];
    }

    const xuiSet = new Set(m.channels_xui || []);
    for (const lstv of liveSoccerTvListings) {
      if (matchFixtureTeams(m.home_team, m.away_team, lstv.home_team, lstv.away_team)) {
        for (const ch of (lstv.channels_bra || [])) {
          if (isBraEligible && !(m.channels_bra || []).includes(ch)) {
            m.channels_bra = [...(m.channels_bra || []), ch];
          }
        }
        for (const ch of (lstv.channels_xui || [])) xuiSet.add(ch);
      }
    }
    if (xuiSet.size > 0) m.channels_xui = [...xuiSet];

    const mergedAll = [...new Set([...(m.channels_xui || []), ...(m.channels_arg || []), ...(m.channels_bra || [])])];
    if (mergedAll.length > 0) {
      m.channels = mergedAll;
    } else if (!Array.isArray(m.channels)) {
      m.channels = [];
    }
  }

  // Deduplicate matches & validate strictly (ZERO fake matches ever invented)
  const uniqueMatches = [];
  const seen = new Set();
  for (const m of combinedMatches) {
    if (!isValidFixture(m, now)) continue;
    const h = normalizeTeam(m.home_team).slice(0, 8);
    const a = normalizeTeam(m.away_team).slice(0, 8);
    const id = `${m.day}_${h}_${a}`;
    if (!seen.has(id)) {
      seen.add(id);
      uniqueMatches.push(m);
    }
  }

  const workingCount = diagnostics.filter(d => d.status === 'OK').length;
  const failingEntries = diagnostics.filter(d => d.status !== 'OK');
  const failingCount = failingEntries.length;

  let overallHealth = 'HEALTHY';
  if (workingCount === 0) {
    overallHealth = 'DOWN';
  } else if (failingCount > 0) {
    overallHealth = 'DEGRADED';
  }

  const failingSummary = failingEntries.map(f => `${f.provider} (HTTP ${f.httpStatus || 'ERR'})`).join(', ');
  const summary = failingCount > 0
    ? `Synced ${uniqueMatches.length} real fixtures via ${workingCount} working endpoints. Failures: ${failingSummary}`
    : `All ${workingCount} data sources healthy. Synced ${uniqueMatches.length} real fixtures.`;

  const savedDiag = saveDiagnostics({
    last_run: new Date().toISOString(),
    overall_health: overallHealth,
    total_matches: uniqueMatches.length,
    working_sources: workingCount,
    failing_sources: failingCount,
    summary,
    providers: diagnostics
  });

  // Only keep cached data if ALL network providers failed completely;
  // NEVER invent fake matches, and ALWAYS overwrite matches.json when at least 1 live source answered HTTP 200 (even if 0 matches today/tomorrow).
  if (workingCount === 0) {
    console.warn('All live network sources failed! Returning strictly date-validated cache (never fake data).');
    return { matches: loadCachedMatches(), diagnostics: savedDiag };
  }

  const serializedMatches = uniqueMatches.map((m, idx) => {
    const hNorm = normalizeTeam(m.home_team).slice(0, 8);
    const aNorm = normalizeTeam(m.away_team).slice(0, 8);
    return {
      match_id: `${m.day}_${hNorm}_${aNorm}_${idx}`,
      day: m.day,
      day_label: m.day === 'tomorrow' ? 'Tomorrow' : 'Today',
      match_date: m.match_date,
      league: m.league,
      country: m.country,
      badge_class: m.badge_class,
      home_team: m.home_team,
      away_team: m.away_team,
      home_logo: m.home_logo,
      away_logo: m.away_logo,
      local_time: m.local_time,
      morocco_time: m.morocco_time,
      status: m.status_text,
      status_text: m.status_text,
      status_class: m.status_class,
      is_live: Boolean(m.is_live),
      live_minute: m.live_minute || null,
      score: m.score || null,
      kickoff_utc: m.kickoff_utc,
      banner_url: m.banner_url,
      banner_title: m.banner_title || `${m.home_team} vs ${m.away_team}`,
      banner_source_site: m.banner_source_site || 'github.io',
      has_scraped_banner: m.has_scraped_banner ?? false,
      is_shared_league: (m.is_shared_league !== undefined) ? Boolean(m.is_shared_league) : isSharedTournament(m.league, m.country),
      channels_arg: m.channels_arg || [],
      channels_bra: m.channels_bra || [],
      channels_xui: m.channels_xui || [],
      channels: m.channels || [],
      all_unique_channels: m.channels || [],
      source: m.source || 'live'
    };
  });

  const todayArr = serializedMatches.filter(m => m.day === 'today');
  const tomorrowArr = serializedMatches.filter(m => m.day === 'tomorrow');

  try {
    const payload = {
      total_matches: serializedMatches.length,
      last_updated: new Date().toISOString(),
      today: todayArr,
      tomorrow: tomorrowArr,
      matches: serializedMatches
    };

    const matchesPath = path.join(__dirname, 'matches.json');
    fs.writeFileSync(matchesPath, JSON.stringify(payload, null, 4), 'utf8');

    const distMatchesPath = path.join(__dirname, 'dist', 'matches.json');
    if (fs.existsSync(path.dirname(distMatchesPath))) {
      fs.writeFileSync(distMatchesPath, JSON.stringify(payload, null, 4), 'utf8');
    }
  } catch (err) {
    console.warn('Could not persist updated matches.json:', err);
  }

  return { matches: serializedMatches, diagnostics: savedDiag };
}
