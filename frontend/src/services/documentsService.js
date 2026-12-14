import { ApiError, formatFastApiError } from './apiService.js';

const URL_PAR_DEFAUT = (import.meta.env?.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');
export const USE_MOCK_DOCUMENTS = (import.meta.env?.VITE_USE_MOCK_DOCUMENTS ?? 'true') !== 'false';

function attendre(ms = 350) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export class ErreurDocuments extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ErreurDocuments';
    this.status = status;
    this.detail = detail;
  }
}

export function creerServiceDocuments({ baseUrl = URL_PAR_DEFAUT, fetchFn } = {}) {
  const executer = fetchFn || globalThis.fetch.bind(globalThis);

  const envoyerJson = async (chemin, token, options = {}) => {
    let reponse;
    try {
      reponse = await executer(`${baseUrl}${chemin}`, {
        ...options,
        headers: {
          Accept: 'application/json',
          ...(options.body ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(options.headers || {}),
        },
      });
    } catch (erreurReseau) {
      throw new ErreurDocuments(
        'Impossible de contacter le serveur. Vérifiez votre connexion.',
        0,
        erreurReseau
      );
    }

    let corps = null;
    try {
      corps = await reponse.json();
    } catch {
      corps = null;
    }
    if (!reponse.ok) {
      if (reponse.status === 401) {
        throw new ErreurDocuments('Votre session a expiré. Veuillez vous reconnecter.', 401, corps);
      }
      throw new ErreurDocuments(formatFastApiError(corps, "Une erreur est survenue."), reponse.status, corps);
    }
    return corps;
  };

  return {
    // API réelle: GET /candidatures
    async listerCandidatures(token, { limit = 100, offset = 0, ordre = 'recent' } = {}) {
      const params = new URLSearchParams({ limit: String(limit), offset: String(offset), ordre });
      const corps = await envoyerJson(`/candidatures?${params.toString()}`, token);
      return {
        total: corps.total,
        candidatures: corps.items.map((ligne) => ({
          id: ligne.id_candidature,
          statut: ligne.statut,
          dateEnvoi: ligne.date_envoi,
          idOffre: ligne.id_offre,
          titre: ligne.titre,
          entreprise: ligne.entreprise,
          ville: ligne.ville || '',
          score: Math.round(Number(ligne.score_matching) || 0),
        })),
      };
    },

    // API réelle: GET /candidatures/{id_candidature}
    async lireCandidature(token, idCandidature) {
      const corps = await envoyerJson(`/candidatures/${idCandidature}`, token);
      return {
        idCandidature: corps.id_candidature,
        idMatching: corps.id_matching,
        statut: corps.statut,
        lettreMotivation: corps.lettre_motivation,
        dateCreation: corps.date_creation,
      };
    },

    // API réelle: POST /documents/export
    async exporterDocument(token, { contenu, titre, format }) {
      if (!token) {
        throw new ApiError("Jeton d'authentification manquant.", 401, 'UNAUTHORIZED');
      }
      let reponse;
      try {
        reponse = await executer(`${baseUrl}/documents/export`, {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
            Accept: format === 'pdf'
              ? 'application/pdf'
              : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
          },
          body: JSON.stringify({ contenu, titre, format }),
        });
      } catch (erreurReseau) {
        throw new ErreurDocuments(
          'Impossible de contacter le serveur. Vérifiez votre connexion.',
          0,
          erreurReseau
        );
      }

      if (!reponse.ok) {
        let corps = null;
        try {
          corps = await reponse.json();
        } catch {
          corps = null;
        }
        if (reponse.status === 401) {
          throw new ErreurDocuments('Votre session a expiré. Veuillez vous reconnecter.', 401, corps);
        }
        if (reponse.status === 422) {
          throw new ErreurDocuments(formatFastApiError(corps, 'Les données à exporter sont invalides.'), 422, corps);
        }
        throw new ErreurDocuments(formatFastApiError(corps, "L'export du document a échoué."), reponse.status, corps);
      }

      const disposition = reponse.headers?.get?.('content-disposition') || '';
      const correspondance = disposition.match(/(?:filename\*=UTF-8''|filename=")([^";]+)/i);
      const nomFichier = correspondance?.[1]
        ? decodeURIComponent(correspondance[1].replace(/"$/, ''))
        : `candidature.${format}`;
      return { blob: await reponse.blob(), filename: nomFichier };
    },

    // Mock: PATCH /candidatures/{id}/lettre avec { lettre_motivation }
    async enregistrerLettreMock(idCandidature, texte) {
      await attendre();
      return { idCandidature, lettreMotivation: texte, mode: 'mock' };
    },

    // Mock: POST /candidatures/{id}/regenerer
    async regenererLettreMock(idCandidature) {
      await attendre();
      return {
        idCandidature,
        lettreMotivation:
          'À l’attention de l’équipe recrutement,\n\nJe souhaite vous proposer ma candidature. ' +
          'Cette lettre a été régénérée à titre de démonstration.\n\nCordialement',
        mode: 'mock',
      };
    },

    // Mock: POST /candidatures/{id}/valider avec { type_document: "lettre"|"cv" }
    async validerDocumentMock(idCandidature, typeDocument) {
      await attendre();
      return { idCandidature, typeDocument, valide: true, mode: 'mock' };
    },

    // Mock: tout ce qui concerne le CV adapté
    async lireCvMock(idCandidature, candidature) {
      await attendre();
      return {
        idCandidature,
        contenu: `CV ADAPTÉ — ${String(candidature?.titre || 'Candidature').toUpperCase()}\n` +
          `${String(candidature?.entreprise || 'Entreprise')}\n\n` +
          'PROFIL\nCandidat · CV adapté généré en démonstration\n\n' +
          'COMPÉTENCES\nÀ compléter selon les compétences du profil',
        mode: 'mock',
      };
    },
  };
}

export const serviceDocuments = creerServiceDocuments();
