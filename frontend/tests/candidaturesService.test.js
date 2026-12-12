import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  ErreurCandidatures,
  creerServiceCandidatures,
  parametresListe,
} from '../src/services/candidaturesService.js';

function fetchSimule(statut, corps, appels = []) {
  return async (url, options) => {
    appels.push({ url, options });
    return {
      ok: statut >= 200 && statut < 300,
      status: statut,
      json: async () => corps,
    };
  };
}

const LIGNE = {
  id_candidature: 7,
  statut: 'ENTRETIEN',
  date_envoi: '2026-11-05T10:00:00',
  id_offre: 3,
  titre: 'Data Engineer',
  entreprise: 'Nord Conseil',
  ville: null,
  score_matching: 83.6,
};

test('les paramètres de liste gèrent filtre, recherche, ordre et page', () => {
  const parametres = parametresListe({ statut: 'REFUS', recherche: '  data ', ordre: 'ancien', page: 3 });
  assert.equal(parametres.toString(), 'statut=REFUS&recherche=data&ordre=ancien&limit=10&offset=20');
  assert.equal(parametresListe().toString(), 'ordre=recent&limit=10&offset=0');
});

test('la liste envoie le jeton et convertit les lignes', async () => {
  const appels = [];
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: fetchSimule(200, { total: 1, limit: 10, offset: 0, items: [LIGNE], resume: { ENTRETIEN: 1 } }, appels),
  });

  const resultat = await service.listerCandidatures('jeton-test', { page: 1 });

  assert.equal(appels[0].url, '/api/v1/candidatures?ordre=recent&limit=10&offset=0');
  assert.equal(appels[0].options.headers.Authorization, 'Bearer jeton-test');
  assert.equal(resultat.total, 1);
  assert.deepEqual(resultat.candidatures[0], {
    id: 7,
    statut: 'ENTRETIEN',
    dateEnvoi: '2026-11-05T10:00:00',
    idOffre: 3,
    titre: 'Data Engineer',
    entreprise: 'Nord Conseil',
    ville: '',
    score: 84,
  });
  assert.deepEqual(resultat.resume, { POSTULEE: 0, ACCEPTE: 0, ENTRETIEN: 1, REFUS: 0 });
});

test('le changement de statut envoie un PATCH JSON', async () => {
  const appels = [];
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: fetchSimule(200, { ...LIGNE, statut: 'REFUS' }, appels),
  });

  const candidature = await service.changerStatut('jeton-test', 7, 'REFUS');

  assert.equal(appels[0].url, '/api/v1/candidatures/7/statut');
  assert.equal(appels[0].options.method, 'PATCH');
  assert.equal(appels[0].options.headers['Content-Type'], 'application/json');
  assert.equal(appels[0].options.body, JSON.stringify({ statut: 'REFUS' }));
  assert.equal(candidature.statut, 'REFUS');
});

test("l'abonnement garde null pour une limite illimitée", async () => {
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: fetchSimule(200, {
      formule: { nom: 'PREMIUM' },
      offres: { limite: null, utilise: 4, restant: null },
      lettres: { limite: null, utilise: 1, restant: null },
      renouvellement: '2027-01-01',
    }),
  });

  const abonnement = await service.lireAbonnement('jeton-test');

  assert.equal(abonnement.formule, 'PREMIUM');
  assert.deepEqual(abonnement.offres, { limite: null, utilise: 4, restant: null });
  assert.equal(abonnement.renouvellement, '2027-01-01');
});

test('une réponse 401 donne une erreur avec son statut', async () => {
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: fetchSimule(401, { detail: 'Jeton invalide ou expiré' }),
  });

  await assert.rejects(service.listerCandidatures('jeton-test'), (erreur) => {
    assert.ok(erreur instanceof ErreurCandidatures);
    assert.equal(erreur.status, 401);
    assert.equal(erreur.message, 'Jeton invalide ou expiré');
    return true;
  });
});

test('une panne réseau donne le statut 0 et un message clair', async () => {
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: async () => {
      throw new TypeError('Failed to fetch');
    },
  });

  await assert.rejects(service.changerStatut('jeton-test', 1, 'REFUS'), (erreur) => {
    assert.equal(erreur.status, 0);
    assert.equal(erreur.message, 'Impossible de contacter le serveur. Veuillez réessayer.');
    return true;
  });
});

test("le message détaillé d'une erreur 403 est repris", async () => {
  const service = creerServiceCandidatures({
    baseUrl: '/api/v1',
    fetchFn: fetchSimule(403, { detail: { code: 'QUOTA_DEPASSE', message: 'Limite atteinte.' } }),
  });

  await assert.rejects(service.lireAbonnement('jeton-test'), { status: 403, message: 'Limite atteinte.' });
});
