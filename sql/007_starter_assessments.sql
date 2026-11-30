BEGIN;
DELETE FROM fuzzy_terms t USING linguistic_variables v
WHERE t.variable_id=v.id AND v.name='Температура' AND t.name='Тепло — 1000 точек';
UPDATE fuzzy_terms t SET type='gaussian',params=d.params::jsonb
FROM linguistic_variables v,
 (VALUES ('Скорость автомобиля','Высокая','{"center":170,"sigma":25}'),
         ('Возраст человека','Пожилой','{"center":85,"sigma":12}'))
 AS d(variable_name,term_name,params)
WHERE t.variable_id=v.id AND v.name=d.variable_name AND t.name=d.term_name
 AND (t.type IS DISTINCT FROM 'gaussian' OR t.params IS DISTINCT FROM d.params::jsonb);
COMMIT;
