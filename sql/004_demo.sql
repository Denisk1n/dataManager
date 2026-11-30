BEGIN;
INSERT INTO linguistic_variables(name,range_min,range_max) VALUES('Температура',0,40) ON CONFLICT DO NOTHING;
INSERT INTO fuzzy_terms(variable_id,name,type,params)
SELECT id,'Холодно','trapezoidal','{"a":0,"b":0,"c":10,"d":18}'::jsonb FROM linguistic_variables WHERE name='Температура'
UNION ALL SELECT id,'Тепло','triangular','{"a":14,"b":22,"c":30}'::jsonb FROM linguistic_variables WHERE name='Температура'
UNION ALL SELECT id,'Жарко','gaussian','{"center":34,"sigma":4}'::jsonb FROM linguistic_variables WHERE name='Температура'
ON CONFLICT(variable_id,name) DO NOTHING;
INSERT INTO linguistic_variables(name,range_min,range_max)
VALUES ('Скорость автомобиля',0,200),('Возраст человека',0,100)
ON CONFLICT(name) DO NOTHING;
INSERT INTO fuzzy_terms(variable_id,name,type,params)
SELECT v.id,d.name,d.type,d.params::jsonb
FROM (VALUES
 ('Скорость автомобиля','Низкая','trapezoidal','{"a":0,"b":0,"c":30,"d":70}'),
 ('Скорость автомобиля','Средняя','triangular','{"a":40,"b":90,"c":140}'),
 ('Скорость автомобиля','Высокая','trapezoidal','{"a":100,"b":150,"c":200,"d":200}'),
 ('Возраст человека','Молодой','trapezoidal','{"a":0,"b":0,"c":20,"d":35}'),
 ('Возраст человека','Средний','triangular','{"a":25,"b":45,"c":65}'),
 ('Возраст человека','Пожилой','trapezoidal','{"a":55,"b":75,"c":100,"d":100}')
) AS d(variable_name,name,type,params)
JOIN linguistic_variables v ON v.name=d.variable_name
ON CONFLICT(variable_id,name) DO NOTHING;
COMMIT;
