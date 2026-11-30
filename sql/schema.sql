CREATE TABLE IF NOT EXISTS users (
  id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  email         VARCHAR(255) NOT NULL UNIQUE,
  username      VARCHAR(50)  NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('user', 'admin') NOT NULL DEFAULT 'user',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ingredients (
  id   INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL UNIQUE,
  unit VARCHAR(20)  NOT NULL            -- one unit per ingredient (g, ml, pcs): no conversions
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS recipes (
  id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  owner_id     INT UNSIGNED NOT NULL,
  title        VARCHAR(150) NOT NULL,
  instructions TEXT,
  is_public    BOOLEAN NOT NULL DEFAULT FALSE,
  created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE CASCADE,
  INDEX idx_recipes_public_title (is_public, title)   -- browsing public recipes by title
) ENGINE=InnoDB;

-- Which ingredients a recipe needs, and how much (many-to-many between recipes and ingredients).
CREATE TABLE IF NOT EXISTS recipe_ingredients (
  recipe_id     INT UNSIGNED NOT NULL,
  ingredient_id INT UNSIGNED NOT NULL,
  quantity      DECIMAL(10,2) NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (recipe_id, ingredient_id),
  FOREIGN KEY (recipe_id)     REFERENCES recipes (id) ON DELETE CASCADE,
  FOREIGN KEY (ingredient_id) REFERENCES ingredients (id)
) ENGINE=InnoDB;

-- What each user has on hand. The CHECK keeps the pantry from ever going negative.
CREATE TABLE IF NOT EXISTS pantry_items (
  user_id       INT UNSIGNED NOT NULL,
  ingredient_id INT UNSIGNED NOT NULL,
  quantity      DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK (quantity >= 0),
  PRIMARY KEY (user_id, ingredient_id),
  FOREIGN KEY (user_id)       REFERENCES users (id) ON DELETE CASCADE,
  FOREIGN KEY (ingredient_id) REFERENCES ingredients (id)
) ENGINE=InnoDB;

-- History of cooked meals. Deleting a recipe keeps the log row (recipe_id becomes NULL).
CREATE TABLE IF NOT EXISTS meal_logs (
  id        INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id   INT UNSIGNED NOT NULL,
  recipe_id INT UNSIGNED NULL,
  logged_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id)   REFERENCES users (id)   ON DELETE CASCADE,
  FOREIGN KEY (recipe_id) REFERENCES recipes (id) ON DELETE SET NULL,
  INDEX idx_meal_logs_user_time (user_id, logged_at)   -- a user's history, newest first
) ENGINE=InnoDB;
