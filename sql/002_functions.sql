BEGIN;
CREATE OR REPLACE FUNCTION finite_number(value jsonb) RETURNS float8
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE result float8;
BEGIN
 IF jsonb_typeof(value) IS DISTINCT FROM 'number' THEN
  RAISE EXCEPTION 'Ожидалось конечное число' USING ERRCODE='22023';
 END IF;
 result := value::text::float8;
 IF NOT (result > '-Infinity'::float8 AND result < 'Infinity'::float8) THEN
  RAISE EXCEPTION 'Число должно быть конечным' USING ERRCODE='22023';
 END IF;
 RETURN result;
END $$;
CREATE OR REPLACE FUNCTION validate_params(kind text, p jsonb) RETURNS void
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE a float8; b float8; c float8; d float8; point jsonb; prev float8; x float8; y float8;
BEGIN
 IF jsonb_typeof(p) IS DISTINCT FROM 'object' THEN
  RAISE EXCEPTION 'params должен быть объектом' USING ERRCODE='22023';
 END IF;
 IF kind IN ('triangular','trapezoidal') THEN
  a := finite_number(p->'a'); b := finite_number(p->'b'); c := finite_number(p->'c');
  IF kind='triangular' THEN
   IF NOT (a<=b AND b<=c AND a<c) THEN
    RAISE EXCEPTION 'Требуется a ≤ b ≤ c и a < c' USING ERRCODE='22023';
   END IF;
  ELSE
   d := finite_number(p->'d');
   IF NOT (a<=b AND b<=c AND c<=d AND a<d) THEN
    RAISE EXCEPTION 'Требуется a ≤ b ≤ c ≤ d и a < d' USING ERRCODE='22023';
   END IF;
  END IF;
 ELSIF kind='gaussian' THEN
  a := finite_number(p->'center'); b := finite_number(p->'sigma');
  IF b<=0 THEN RAISE EXCEPTION 'sigma должен быть > 0' USING ERRCODE='22023'; END IF;
 ELSIF kind='tabular' THEN
  IF jsonb_typeof(p->'points') IS DISTINCT FROM 'array' THEN
   RAISE EXCEPTION 'points должен быть массивом' USING ERRCODE='22023';
  END IF;
  IF jsonb_array_length(p->'points')<2 THEN
   RAISE EXCEPTION 'Нужны минимум две точки' USING ERRCODE='22023';
  END IF;
  FOR point IN SELECT value FROM jsonb_array_elements(p->'points') LOOP
   IF jsonb_typeof(point) IS DISTINCT FROM 'array' THEN
    RAISE EXCEPTION 'Точка должна быть парой [x, mu]' USING ERRCODE='22023';
   END IF;
   IF jsonb_array_length(point)<>2 THEN
    RAISE EXCEPTION 'Точка должна быть парой [x, mu]' USING ERRCODE='22023';
   END IF;
   x:=finite_number(point->0); y:=finite_number(point->1);
   IF (prev IS NOT NULL AND x<=prev) OR y<0 OR y>1 THEN
    RAISE EXCEPTION 'x должны возрастать, mu должен быть от 0 до 1' USING ERRCODE='22023';
   END IF;
   prev:=x;
  END LOOP;
 ELSE RAISE EXCEPTION 'Неизвестный тип функции: %',kind USING ERRCODE='22023';
 END IF;
END $$;
CREATE OR REPLACE FUNCTION validate_term_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM validate_params(NEW.type,NEW.params); RETURN NEW; END $$;
DROP TRIGGER IF EXISTS validate_term ON fuzzy_terms;
CREATE TRIGGER validate_term BEFORE INSERT OR UPDATE ON fuzzy_terms
 FOR EACH ROW EXECUTE FUNCTION validate_term_trigger();
CREATE OR REPLACE FUNCTION membership(kind text,p jsonb,x float8) RETURNS float8
LANGUAGE plpgsql IMMUTABLE STRICT AS $$
DECLARE a float8; b float8; c float8; d float8; point jsonb; px float8; py float8; nx float8; ny float8; z float8;
BEGIN
 PERFORM validate_params(kind,p);
 IF NOT (x > '-Infinity'::float8 AND x < 'Infinity'::float8) THEN
  RAISE EXCEPTION 'x должен быть конечным' USING ERRCODE='22023';
 END IF;
 IF kind='gaussian' THEN
  z:=abs((x-(p->>'center')::float8)/(p->>'sigma')::float8);
  IF z>38 THEN RETURN 0; END IF;
  RETURN exp(-0.5*z*z);
 ELSIF kind='tabular' THEN
  FOR point IN SELECT value FROM jsonb_array_elements(p->'points') LOOP
   nx:=(point->>0)::float8; ny:=(point->>1)::float8;
   IF x<=nx THEN
    IF px IS NULL THEN RETURN ny; END IF;
    RETURN py+(ny-py)*(x-px)/(nx-px);
   END IF;
   px:=nx; py:=ny;
  END LOOP;
  RETURN py;
 END IF;
 a:=(p->>'a')::float8; b:=(p->>'b')::float8; c:=(p->>'c')::float8;
 IF kind='triangular' THEN
  IF x<a OR x>c THEN RETURN 0; END IF;
  IF x=b THEN RETURN 1; END IF;
  IF x<b THEN RETURN (x-a)/(b-a); END IF;
  RETURN (c-x)/(c-b);
 END IF;
 d:=(p->>'d')::float8;
 IF x<a OR x>d THEN RETURN 0; END IF;
 IF x>=b AND x<=c THEN RETURN 1; END IF;
 IF x<b THEN RETURN (x-a)/(b-a); END IF;
 RETURN (d-x)/(d-c);
END $$;
CREATE OR REPLACE FUNCTION term_points(tid bigint,lo float8,hi float8,n integer,features boolean DEFAULT true)
RETURNS TABLE(x float8,mu float8) LANGUAGE plpgsql STABLE AS $$
DECLARE t fuzzy_terms; extras float8[] := '{}';
BEGIN
 IF lo IS NULL OR hi IS NULL OR n IS NULL OR features IS NULL OR
 NOT (lo > '-Infinity'::float8 AND hi < 'Infinity'::float8 AND lo<hi) OR n<2 OR n>100000 THEN
  RAISE EXCEPTION 'Некорректный диапазон или N (2…100000)' USING ERRCODE='22023';
 END IF;
 SELECT * INTO STRICT t FROM fuzzy_terms WHERE id=tid;
 IF features THEN
  IF t.type='tabular' THEN
   SELECT array_agg((value->>0)::float8) INTO extras FROM jsonb_array_elements(t.params->'points');
  ELSE
   SELECT array_agg(value::text::float8) INTO extras FROM jsonb_each(t.params)
    WHERE key IN ('a','b','c','d','center');
  END IF;
 END IF;
 RETURN QUERY WITH coordinates AS (
  SELECT CASE WHEN i=0 THEN lo WHEN i=n-1 THEN hi ELSE (lo::numeric+(hi::numeric-lo::numeric)*i/(n-1))::float8 END AS v
   FROM generate_series(0,n-1) i
  UNION SELECT unnest(extras)
 ) SELECT v,membership(t.type,t.params,v) FROM coordinates WHERE v BETWEEN lo AND hi ORDER BY v;
END $$;
CREATE OR REPLACE FUNCTION export_term(tid bigint,lo float8,hi float8,n integer,features boolean DEFAULT true)
RETURNS jsonb LANGUAGE sql STABLE AS $$
 SELECT jsonb_build_object('variable_name',v.name,'term_name',t.name,'type',t.type,
  'points',(SELECT jsonb_agg(jsonb_build_array(x,mu) ORDER BY x) FROM term_points(tid,lo,hi,n,features)))
 FROM fuzzy_terms t JOIN linguistic_variables v ON v.id=t.variable_id WHERE t.id=tid;
$$;
CREATE OR REPLACE FUNCTION audit_term() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO operation_log(operation,details) VALUES(TG_OP,jsonb_build_object('old',to_jsonb(OLD),'new',to_jsonb(NEW)));
 RETURN coalesce(NEW,OLD);
END $$;
DROP TRIGGER IF EXISTS audit_term ON fuzzy_terms;
CREATE TRIGGER audit_term AFTER INSERT OR UPDATE OR DELETE ON fuzzy_terms FOR EACH ROW EXECUTE FUNCTION audit_term();
COMMIT;
