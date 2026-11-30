BEGIN;
DELETE FROM fuzzy_terms WHERE variable_id IN (
 SELECT id FROM linguistic_variables WHERE name IN (
  'Test narrow','Большой набор — 1000 термов',
  'Большой набор — 1000 точек','Проверка импорта 30'
 )
);
DELETE FROM linguistic_variables WHERE name IN (
 'Test narrow','Большой набор — 1000 термов',
 'Большой набор — 1000 точек','Проверка импорта 30'
);
COMMIT;
