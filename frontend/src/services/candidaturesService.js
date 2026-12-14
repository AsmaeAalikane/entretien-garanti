import { resumeComplet } from './statutsCandidature.js';

const URL_PAR_DEFAUT = (import.meta.env?.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');

export const TAILLE_PAGE = 10;

export class ErreurCandidatures extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ErreurCandidatures';
    this.status = status;
    this.detail = detail;
  }
}

function messageErreur(status, corps) {
  if (corps && typeof corps.detail === 'string') return corps.detail;
  if (corps && corps.detail && typeof corps.detail.message === 'string') return corps.detail.message;
  if (status === 401) return 'Votre session a expiré. Veuillez vous reconnecter.';
  if (status === 404) return 'Ressource introuvable.';
  if (status >= 500) return 'Une erreur interne du serveur est survenue.';
  return 'Une erreur est survenue.';
}

export function versCandidature(ligne) {
  return {
    id: ligne.id_candidature,
    statut: ligne.statut,
    dateEnvoi: ligne.date_envoi,
    idOffre: ligne.id_offre,
    titre: ligne.titre,
    entreprise: ligne.entreprise,
    ville: ligne.ville || '',
    score: Math.round(Number(ligne.score_matching) || 0),
  };
}

export function versAbonnement(corps) {
  const usage = (bloc) => ({
    limite: bloc.limite,
    utilise: bloc.utilise,
    restant: bloc.restant,
  });
  return {
    formule: corps.formule.nom,
    offres: usage(corps.offres),
    lettres: usage(corps.lettres),
    renouvellement: corps.renouvellement,
  };
}

export function parametresListe({ statut = '', recherche = '', ordre = 'recent', page = 1 } = {}) {
  const parametres = new URLSearchParams();
  if (statut) parametres.set('statut', statut);
  if (recherche.trim()) parametres.set('recherche', recherche.trim());
  parametres.set('ordre', ordre === 'ancien' ? 'ancien' : 'recent');
  parametres.set('limit', String(TAILLE_PAGE));
  parametres.set('offset', String((Math.max(page, 1) - 1) * TAILLE_PAGE));
  return parametres;
}

export function creerServiceCandidatures({ baseUrl = URL_PAR_DEFAUT, fetchFn } = {}) {
  const envoyer = async (chemin, token, options = {}) => {
    const executer = fetchFn || globalThis.fetch.bind(globalThis);
    let reponse;
    try {
      reponse = await executer(`${baseUrl}${chemin}`, {
        ...options,
        headers: {
          Accept: 'application/json',
          ...(options.body ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
    } catch (erreurReseau) {
      throw new ErreurCandidatures('Impossible de contacter le serveur. Veuillez réessayer.', 0, erreurReseau);
    }
    let corps = null;
    try {
      corps = await reponse.json();
    } catch {
      corps = null;
    }
    if (!reponse.ok) {
      throw new ErreurCandidatures(messageErreur(reponse.status, corps), reponse.status, corps);
    }
    return corps;
  };

  return {
    async listerCandidatures(token, filtres) {
      const corps = await envoyer(`/candidatures?${parametresListe(filtres)}`, token);
      return {
        total: corps.total,
        candidatures: corps.items.map(versCandidature),
        resume: resumeComplet(corps.resume),
      };
    },

    async changerStatut(token, idCandidature, statut) {
      const corps = await envoyer(`/candidatures/${idCandidature}/statut`, token, {
        method: 'PATCH',
        body: JSON.stringify({ statut }),
      });
      return versCandidature(corps);
    },

    async lireAbonnement(token) {
      return versAbonnement(await envoyer('/abonnement', token));
    },
  };
}

export const serviceCandidatures = creerServiceCandidatures();
