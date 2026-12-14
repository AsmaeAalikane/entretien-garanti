import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  LIMITE_CONTENU_EXPORT,
  LIMITE_TITRE_EXPORT,
  calculerStatutDocument,
  comparerLignesTexte,
  detecterCompetencesAbsentes,
  preparerExportDocument,
} from '../src/services/documentsUtils.js';

test('la comparaison ligne à ligne signale les ajouts et suppressions', () => {
  const diff = comparerLignesTexte('Première ligne\nAncienne ligne', 'Première ligne\nNouvelle ligne');

  assert.equal(diff[0].type, 'inchange');
  assert.ok(diff.some((ligne) => ligne.type === 'supprime' && ligne.texte === 'Ancienne ligne'));
  assert.ok(diff.some((ligne) => ligne.type === 'ajoute' && ligne.texte === 'Nouvelle ligne'));
});

test('la vérification ignore les compétences absentes du profil quand la liste est vide', () => {
  assert.deepEqual(detecterCompetencesAbsentes('Maîtrise de Docker et Kubernetes', []), {
    disponibles: false,
    absentes: [],
  });
});

test('la vérification détecte uniquement les compétences techniques non présentes dans le profil', () => {
  const resultat = detecterCompetencesAbsentes(
    'Expérience avec Python, Docker et Kubernetes.',
    ['Python', 'SQL']
  );

  assert.equal(resultat.disponibles, true);
  assert.deepEqual(resultat.absentes, ['Docker', 'Kubernetes']);
});

test('le statut est Brouillon puis Modifié puis Validé', () => {
  assert.equal(calculerStatutDocument({
    texteEditeur: 'Texte généré',
    texteSauvegarde: 'Texte généré',
    texteGenere: 'Texte généré',
  }), 'Brouillon');

  assert.equal(calculerStatutDocument({
    texteEditeur: 'Texte corrigé',
    texteSauvegarde: 'Texte corrigé',
    texteGenere: 'Texte généré',
  }), 'Modifié');

  assert.equal(calculerStatutDocument({
    texteEditeur: 'Texte validé',
    texteSauvegarde: 'Texte validé',
    texteGenere: 'Texte généré',
    valide: true,
  }), 'Validé');
});

test("la préparation de l'export tronque proprement le titre et conserve le contenu", () => {
  const titre = 'A'.repeat(LIMITE_TITRE_EXPORT + 25);
  const demande = preparerExportDocument({
    contenu: '  Contenu édité  ',
    titre,
    format: 'docx',
  });

  assert.equal(demande.contenu, 'Contenu édité');
  assert.equal(demande.titre.length, LIMITE_TITRE_EXPORT);
  assert.equal(demande.format, 'docx');

  assert.equal(preparerExportDocument({
    contenu: 'A'.repeat(LIMITE_CONTENU_EXPORT + 1),
    titre: 'Titre',
    format: 'pdf',
  }).contenu.length, LIMITE_CONTENU_EXPORT + 1);
  assert.equal(preparerExportDocument({ contenu: 'x', titre: 'x', format: 'xls' }).format, null);
});
