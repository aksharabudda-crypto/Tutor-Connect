-- Member 4: database schema
CREATE DATABASE IF NOT EXISTS tutor_app CHARACTER SET utf8mb4;
USE tutor_app;

-- Owned by Member 3. Included (IF NOT EXISTS) so this module runs standalone.
CREATE TABLE IF NOT EXISTS users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('student','tutor') NOT NULL,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tutor availability: one row = one bookable time slot
CREATE TABLE IF NOT EXISTS availability_slots (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    tutor_id   INT NOT NULL,
    slot_date  DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time   TIME NOT NULL,
    is_booked  TINYINT(1) NOT NULL DEFAULT 0,
    mode       ENUM('online','offline','both') NOT NULL DEFAULT 'both',
    location   VARCHAR(255) NULL,            -- venue for offline sessions
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tutor_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE KEY uq_tutor_slot (tutor_id, slot_date, start_time),
    INDEX idx_tutor_date (tutor_id, slot_date)
);

-- Booking requests
CREATE TABLE IF NOT EXISTS bookings (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    student_id    INT NOT NULL,
    tutor_id      INT NOT NULL,
    slot_id       INT NOT NULL,
    subject       VARCHAR(100) NOT NULL,
    notes         TEXT,
    mode          ENUM('online','offline') NOT NULL DEFAULT 'online',
    location      VARCHAR(255) NULL,         -- offline: venue / student address
    meeting_link  VARCHAR(255) NULL,         -- online: set by tutor on accept
    status        ENUM('pending','accepted','rejected','cancelled','completed')
                  NOT NULL DEFAULT 'pending',
    repeated_from INT NULL,                 -- original booking if this is a repeat
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id)    REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (tutor_id)      REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (slot_id)       REFERENCES availability_slots(id) ON DELETE CASCADE,
    FOREIGN KEY (repeated_from) REFERENCES bookings(id) ON DELETE SET NULL,
    INDEX idx_student (student_id, status),
    INDEX idx_tutor   (tutor_id, status),
    INDEX idx_slot    (slot_id, status)
);

-- Tutor profile (Member 3)
CREATE TABLE IF NOT EXISTS tutor_profiles (
    user_id          INT PRIMARY KEY,
    subjects         VARCHAR(255) DEFAULT '',
    bio              TEXT,
    hourly_rate      DECIMAL(8,2) DEFAULT 0,
    experience_years INT DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
