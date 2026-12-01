-- Relational schema for the Olist subset (MySQL 9.0, InnoDB, utf8mb4).
-- Child rows cascade on order deletion, mirroring MongoDB's embedded arrays.
-- utf8mb4_bin: byte-exact, case-sensitive keys, like MongoDB string _ids.

CREATE TABLE customers (
  customer_id        VARCHAR(40)  NOT NULL,
  customer_unique_id VARCHAR(40)  NOT NULL,
  zip_code_prefix    VARCHAR(10)  NULL,
  city               VARCHAR(64)  NULL,
  state              VARCHAR(4)   NULL,
  PRIMARY KEY (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE sellers (
  seller_id       VARCHAR(40) NOT NULL,
  zip_code_prefix VARCHAR(10) NULL,
  city            VARCHAR(64) NULL,
  state           VARCHAR(4)  NULL,
  PRIMARY KEY (seller_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE products (
  product_id         VARCHAR(40) NOT NULL,
  category_name      VARCHAR(64) NULL,
  name_length        INT NULL,
  description_length INT NULL,
  photos_qty         INT NULL,
  weight_g           INT NULL,
  length_cm          INT NULL,
  height_cm          INT NULL,
  width_cm           INT NULL,
  PRIMARY KEY (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE orders (
  order_id              VARCHAR(40) NOT NULL,
  customer_id           VARCHAR(40) NOT NULL,
  status                VARCHAR(16) NULL,
  purchase_ts           DATETIME    NULL,
  approved_at           DATETIME    NULL,
  delivered_carrier_at  DATETIME    NULL,
  delivered_customer_at DATETIME    NULL,
  estimated_delivery_at DATETIME    NULL,
  PRIMARY KEY (order_id),
  KEY idx_orders_customer (customer_id),
  KEY idx_orders_purchase (purchase_ts),
  CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE order_items (
  order_id          VARCHAR(40)   NOT NULL,
  item_seq          INT           NOT NULL,
  product_id        VARCHAR(40)   NOT NULL,
  seller_id         VARCHAR(40)   NOT NULL,
  shipping_limit_at DATETIME      NULL,
  price             DECIMAL(10,2) NULL,
  freight_value     DECIMAL(10,2) NULL,
  PRIMARY KEY (order_id, item_seq),
  KEY idx_items_product (product_id),
  KEY idx_items_seller (seller_id),
  CONSTRAINT fk_items_order   FOREIGN KEY (order_id)   REFERENCES orders (order_id) ON DELETE CASCADE,
  CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES products (product_id),
  CONSTRAINT fk_items_seller  FOREIGN KEY (seller_id)  REFERENCES sellers (seller_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE payments (
  order_id     VARCHAR(40)   NOT NULL,
  payment_seq  INT           NOT NULL,
  payment_type VARCHAR(20)   NULL,
  installments INT           NULL,
  value        DECIMAL(10,2) NULL,
  PRIMARY KEY (order_id, payment_seq),
  CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES orders (order_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
