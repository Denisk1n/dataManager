BEGIN;
INSERT INTO linguistic_variables(name,range_min,range_max) VALUES('Температура',0,40) ON CONFLICT DO NOTHING;
INSERT INTO fuzzy_terms(variable_id,name,type,params)
SELECT id,'Холодно','trapezoidal','{"a":0,"b":0,"c":10,"d":18}'::jsonb FROM linguistic_variables WHERE name='Температура'
UNION ALL SELECT id,'Тепло','triangular','{"a":14,"b":22,"c":30}'::jsonb FROM linguistic_variables WHERE name='Температура'
UNION ALL SELECT id,'Жарко','gaussian','{"center":34,"sigma":4}'::jsonb FROM linguistic_variables WHERE name='Температура'
ON CONFLICT(variable_id,name) DO NOTHING;
COMMIT;
