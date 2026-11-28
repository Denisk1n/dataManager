BEGIN;
CREATE OR REPLACE FUNCTION import_record(batch bigint,num integer,record jsonb) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE vid bigint; lo float8; hi float8; existing linguistic_variables; reason text;
BEGIN
 INSERT INTO import_records(batch_id,record_number,payload) VALUES(batch,num,record);
 BEGIN
  IF jsonb_typeof(record) IS DISTINCT FROM 'object' OR
   jsonb_typeof(record->'variable_name') IS DISTINCT FROM 'string' OR
   jsonb_typeof(record->'term_name') IS DISTINCT FROM 'string' THEN
   RAISE EXCEPTION 'Нужны строковые variable_name и term_name' USING ERRCODE='22023';
  END IF;
  lo:=finite_number(record->'range_min'); hi:=finite_number(record->'range_max');
  PERFORM validate_params(record->>'type',record->'params');
  INSERT INTO linguistic_variables(name,range_min,range_max)
   VALUES(record->>'variable_name',lo,hi) ON CONFLICT(name) DO NOTHING;
  SELECT * INTO STRICT existing FROM linguistic_variables WHERE name=record->>'variable_name' FOR UPDATE;
  vid:=existing.id;
  IF existing.range_min<>lo OR existing.range_max<>hi THEN
   RAISE EXCEPTION 'Диапазон существующей переменной отличается' USING ERRCODE='22023';
  END IF;
  INSERT INTO fuzzy_terms(variable_id,name,type,params)
   VALUES(vid,record->>'term_name',record->>'type',record->'params')
   ON CONFLICT(variable_id,name) DO UPDATE SET type=excluded.type,params=excluded.params;
  UPDATE import_records SET accepted=true WHERE batch_id=batch AND record_number=num;
 EXCEPTION WHEN data_exception OR integrity_constraint_violation THEN
  GET STACKED DIAGNOSTICS reason=MESSAGE_TEXT;
  UPDATE import_records SET error=reason WHERE batch_id=batch AND record_number=num;
 END;
 RETURN reason;
END $$;
COMMIT;
