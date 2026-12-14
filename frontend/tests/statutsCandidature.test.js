import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  STATUTS_CANDIDATURE,
  etapesEntonnoir,
  regleArretActive,
  resumeComplet,
  statutDepuisValeur,
} from '../src/services/statutsCandidature.js';

test('les 4 statuts suivent la correspondance backend vers interface', () => {
  assert.deepEqual(
    STATUTS_CANDIDATURE.map(({ valeur, libelle }) => [valeur, libelle]),
    [
      ['POSTULEE', 'Envoyée'],
      ['ACCEPTE', 'Réponse'],
      ['ENTRETIEN', 'Entretien'],
      ['REFUS', 'Refus'],
    ]
  );
});

test('chaque statut a un badge avec fond et texte', () => {
  for (const statut of STATUTS_CANDIDATURE) {
    assert.match(statut.badge, /^bg-\S+ text-\S+$/);
  }
});

test('un statut inconnu reste affichable', () => {
  assert.equal(statutDepuisValeur('AUTRE').libelle, 'AUTRE');
  assert.equal(statutDepuisValeur(undefined).libelle, 'Inconnu');
});

test('le résumé est complété à zéro', () => {
  assert.deepEqual(resumeComplet({ ENTRETIEN: 2 }), {
    POSTULEE: 0,
    ACCEPTE: 0,
    ENTRETIEN: 2,
    REFUS: 0,
  });
});

test("l'entonnoir compte envoyées, réponses et entretiens", () => {
  const etapes = etapesEntonnoir({ POSTULEE: 5, ACCEPTE: 2, ENTRETIEN: 1, REFUS: 2 });
  assert.deepEqual(
    etapes.map(({ nombre, pourcentage }) => [nombre, pourcentage]),
    [
      [10, 100],
      [5, 50],
      [1, 10],
    ]
  );
  assert.deepEqual(etapesEntonnoir({}).map(({ pourcentage }) => pourcentage), [0, 0, 0]);
});

test("la règle d'arrêt s'affiche dès un entretien", () => {
  assert.equal(regleArretActive({ POSTULEE: 3 }), false);
  assert.equal(regleArretActive({ ENTRETIEN: 1 }), true);
});
