-- TripMates database schema (MySQL 8.0, InnoDB, utf8mb4)
-- Structure only, no data. Copied from SHOW CREATE TABLE on the cs348_project database.
-- AUTO_INCREMENT counters are left out because they depend on the data.
-- Tables are in dependency order: a table is created after the tables it references.
-- The idx_* indexes support specific features (comments on each line).

CREATE DATABASE IF NOT EXISTS cs348_project
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE cs348_project;

CREATE TABLE `universities` (
  `university_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(150) NOT NULL,
  `country` varchar(100) NOT NULL,
  PRIMARY KEY (`university_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `students` (
  `student_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `email` varchar(255) NOT NULL,
  `university_id` int NOT NULL,
  PRIMARY KEY (`student_id`),
  UNIQUE KEY `email` (`email`),
  KEY `university_id` (`university_id`),
  KEY `idx_students_name` (`name`),  -- organiser / add-student dropdowns ORDER BY name
  CONSTRAINT `students_ibfk_1` FOREIGN KEY (`university_id`) REFERENCES `universities` (`university_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `destinations` (
  `destination_id` int NOT NULL AUTO_INCREMENT,
  `city` varchar(100) NOT NULL,
  `country` varchar(100) NOT NULL,
  PRIMARY KEY (`destination_id`),
  UNIQUE KEY `city` (`city`,`country`),
  KEY `idx_destinations_country_city` (`country`,`city`)  -- destination dropdown ORDER BY country, city
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `tripcategories` (
  `category_id` int NOT NULL AUTO_INCREMENT,
  `category_name` varchar(100) NOT NULL,
  PRIMARY KEY (`category_id`),
  UNIQUE KEY `category_name` (`category_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trips` (
  `trip_id` int NOT NULL AUTO_INCREMENT,
  `title` varchar(150) NOT NULL,
  `organiser_id` int NOT NULL,
  `destination_id` int NOT NULL,
  `category_id` int NOT NULL,
  `departure_date` date NOT NULL,
  `return_date` date NOT NULL,
  `budget_per_person` decimal(10,2) NOT NULL,
  `max_participants` int NOT NULL,
  PRIMARY KEY (`trip_id`),
  KEY `organiser_id` (`organiser_id`),
  KEY `destination_id` (`destination_id`),
  KEY `category_id` (`category_id`),
  KEY `idx_trips_departure` (`departure_date`),  -- report date range; trip lists ORDER BY date
  KEY `idx_trips_budget` (`budget_per_person`),  -- report budget range
  CONSTRAINT `trips_ibfk_1` FOREIGN KEY (`organiser_id`) REFERENCES `students` (`student_id`),
  CONSTRAINT `trips_ibfk_2` FOREIGN KEY (`destination_id`) REFERENCES `destinations` (`destination_id`),
  CONSTRAINT `trips_ibfk_3` FOREIGN KEY (`category_id`) REFERENCES `tripcategories` (`category_id`),
  CONSTRAINT `trips_chk_1` CHECK ((`return_date` >= `departure_date`)),
  CONSTRAINT `trips_chk_2` CHECK ((`budget_per_person` >= 0)),
  CONSTRAINT `trips_chk_3` CHECK ((`max_participants` > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `tripparticipants` (
  `trip_id` int NOT NULL,
  `student_id` int NOT NULL,
  `status` enum('confirmed','waitlisted','cancelled') NOT NULL DEFAULT 'confirmed',
  `joined_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`trip_id`,`student_id`),
  KEY `student_id` (`student_id`),
  KEY `idx_tp_trip_status_joined` (`trip_id`,`status`,`joined_at`),  -- confirmed/waitlist counts, fill rate, waitlist order
  CONSTRAINT `tripparticipants_ibfk_1` FOREIGN KEY (`trip_id`) REFERENCES `trips` (`trip_id`) ON DELETE CASCADE,
  CONSTRAINT `tripparticipants_ibfk_2` FOREIGN KEY (`student_id`) REFERENCES `students` (`student_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `activities` (
  `activity_id` int NOT NULL AUTO_INCREMENT,
  `trip_id` int NOT NULL,
  `activity_name` varchar(150) NOT NULL,
  `activity_date` date NOT NULL,
  `estimated_cost` decimal(10,2) NOT NULL,
  PRIMARY KEY (`activity_id`),
  KEY `idx_activities_trip_date` (`trip_id`,`activity_date`),  -- trip details activities ORDER BY date
  CONSTRAINT `activities_ibfk_1` FOREIGN KEY (`trip_id`) REFERENCES `trips` (`trip_id`) ON DELETE CASCADE,
  CONSTRAINT `activities_chk_1` CHECK ((`estimated_cost` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
