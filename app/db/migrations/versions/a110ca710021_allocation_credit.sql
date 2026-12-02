-- MySQL transactional enforcement. All changes roll back with the user mutation.
-- Counters are separate from measured traffic; existing accounts are never disconnected.
CREATE TABLE IF NOT EXISTS admin_allocation_events (
 id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 admin_id INT NOT NULL,
 user_id INT NULL,
 username VARCHAR(34) NOT NULL,
 delta BIGINT NOT NULL,
 reason VARCHAR(32) NOT NULL,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 INDEX ix_allocation_admin(admin_id, id)
) ENGINE=InnoDB;

CREATE TRIGGER allocation_admin_enable BEFORE UPDATE ON admins FOR EACH ROW
BEGIN
 DECLARE initial_total BIGINT DEFAULT 0;
 DECLARE unlimited_count INT DEFAULT 0;
 IF NEW.allocation_billing=1 AND OLD.allocation_billing=0 THEN
  SELECT COUNT(*) INTO unlimited_count FROM users WHERE admin_id=OLD.id AND (data_limit IS NULL OR data_limit<=0);
  IF unlimited_count>0 THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ALLOCATION_CREDIT: finite user quotas are required';
  END IF;
  IF OLD.allocation_initialized=0 THEN
   SELECT COALESCE(SUM(GREATEST(COALESCE(data_limit,0),COALESCE(used_traffic,0))),0)
    INTO initial_total FROM users WHERE admin_id=OLD.id;
   SET NEW.allocation_used_traffic=initial_total;
   SET NEW.allocation_initialized=1;
   INSERT INTO admin_allocation_events(admin_id,username,delta,reason)
    VALUES(OLD.id,OLD.username,initial_total,'initialize');
  END IF;
  IF NEW.status='limited' THEN SET NEW.status='active'; END IF;
 END IF;
END;

CREATE TRIGGER allocation_user_insert BEFORE INSERT ON users FOR EACH ROW
BEGIN
 DECLARE mode_on INT DEFAULT 0;
 DECLARE initialized INT DEFAULT 0;
 DECLARE balance_used BIGINT DEFAULT 0;
 DECLARE credit_limit BIGINT;
 DECLARE amount BIGINT DEFAULT 0;
 SELECT allocation_billing,allocation_initialized,allocation_used_traffic,data_limit
  INTO mode_on,initialized,balance_used,credit_limit FROM admins WHERE id=NEW.admin_id FOR UPDATE;
 IF mode_on=1 AND COALESCE(NEW.data_limit,0)<=0 THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ALLOCATION_CREDIT: unlimited users are not allowed';
 END IF;
 IF initialized=1 THEN
  SET amount=GREATEST(COALESCE(NEW.data_limit,0),COALESCE(NEW.used_traffic,0));
  IF mode_on=1 AND credit_limit>0 AND balance_used+amount>credit_limit THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ALLOCATION_CREDIT: insufficient allocation credit';
  END IF;
  UPDATE admins SET allocation_used_traffic=allocation_used_traffic+amount WHERE id=NEW.admin_id;
  INSERT INTO admin_allocation_events(admin_id,username,delta,reason)
   VALUES(NEW.admin_id,NEW.username,amount,'create');
 END IF;
END;

CREATE TRIGGER allocation_user_update BEFORE UPDATE ON users FOR EACH ROW
BEGIN
 DECLARE mode_on INT DEFAULT 0;
 DECLARE initialized INT DEFAULT 0;
 DECLARE balance_used BIGINT DEFAULT 0;
 DECLARE credit_limit BIGINT;
 DECLARE amount BIGINT DEFAULT 0;
 DECLARE unused BIGINT DEFAULT 0;
 -- Ordinary usage collection does not lock admin rows or change allocation credit.
 IF NOT(NEW.admin_id <=> OLD.admin_id) OR NOT(NEW.data_limit <=> OLD.data_limit) OR NEW.used_traffic<OLD.used_traffic
  OR NEW.used_traffic>GREATEST(COALESCE(NEW.data_limit,0),OLD.used_traffic) THEN
  IF NOT(NEW.admin_id <=> OLD.admin_id) THEN
   -- Ownership transfers are not sales; refund remaining volume to the old owner,
   -- reserve that same remaining volume for the receiving owner.
   SELECT allocation_initialized INTO initialized FROM admins WHERE id=OLD.admin_id FOR UPDATE;
   SET unused=GREATEST(COALESCE(OLD.data_limit,0)-COALESCE(OLD.used_traffic,0),0);
   IF initialized=1 THEN
    UPDATE admins SET allocation_used_traffic=GREATEST(allocation_used_traffic-unused,0) WHERE id=OLD.admin_id;
    INSERT INTO admin_allocation_events(admin_id,user_id,username,delta,reason)
     VALUES(OLD.admin_id,OLD.id,OLD.username,-unused,'transfer_out');
   END IF;
   SET amount=GREATEST(COALESCE(NEW.data_limit,0)-COALESCE(NEW.used_traffic,0),0);
  ELSE
   SET amount=GREATEST(COALESCE(NEW.data_limit,0),COALESCE(NEW.used_traffic,0))
    -GREATEST(COALESCE(OLD.data_limit,0),COALESCE(OLD.used_traffic,0))
    +GREATEST(COALESCE(OLD.used_traffic,0)-COALESCE(NEW.used_traffic,0),0);
  END IF;
  SELECT allocation_billing,allocation_initialized,allocation_used_traffic,data_limit
   INTO mode_on,initialized,balance_used,credit_limit FROM admins WHERE id=NEW.admin_id FOR UPDATE;
  IF mode_on=1 AND COALESCE(NEW.data_limit,0)<=0 THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ALLOCATION_CREDIT: unlimited users are not allowed';
  END IF;
  IF initialized=1 THEN
   IF amount>0 AND mode_on=1 AND credit_limit>0 AND balance_used+amount>credit_limit
    AND (NOT(NEW.admin_id <=> OLD.admin_id) OR NOT(NEW.data_limit <=> OLD.data_limit) OR NEW.used_traffic<OLD.used_traffic) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ALLOCATION_CREDIT: insufficient allocation credit';
   END IF;
   UPDATE admins SET allocation_used_traffic=GREATEST(allocation_used_traffic+amount,0) WHERE id=NEW.admin_id;
   IF amount<>0 THEN
    INSERT INTO admin_allocation_events(admin_id,user_id,username,delta,reason)
     VALUES(NEW.admin_id,NEW.id,NEW.username,amount,'modify_or_reset');
   END IF;
  END IF;
 END IF;
END;

CREATE TRIGGER allocation_user_delete BEFORE DELETE ON users FOR EACH ROW
BEGIN
 DECLARE initialized INT DEFAULT 0;
 DECLARE unused BIGINT DEFAULT 0;
 SELECT allocation_initialized INTO initialized FROM admins WHERE id=OLD.admin_id FOR UPDATE;
 IF initialized=1 THEN
  SET unused=GREATEST(COALESCE(OLD.data_limit,0)-COALESCE(OLD.used_traffic,0),0);
  UPDATE admins SET allocation_used_traffic=GREATEST(allocation_used_traffic-unused,0) WHERE id=OLD.admin_id;
  INSERT INTO admin_allocation_events(admin_id,user_id,username,delta,reason)
   VALUES(OLD.admin_id,OLD.id,OLD.username,-unused,'delete_refund');
 END IF;
END;
