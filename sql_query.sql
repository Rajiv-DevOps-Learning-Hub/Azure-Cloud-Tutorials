CREATE TABLE Employees (
    EmployeeID INT PRIMARY KEY,
    EmployeeName VARCHAR(100),
    Department VARCHAR(50),
    Salary INT
);

INSERT INTO Employees
VALUES
(1, 'Rajiv', 'DevOps', 40000),
(2, 'Aditya', 'Cloud', 35000),
(3, 'Rahul', 'Database', 30000);


SELECT * FROM Employees;

UPDATE Employees
SET Salary = 50000
WHERE EmployeeID = 1;

SELECT
    COLUMN_NAME,
    DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'Employees'
ORDER BY ORDINAL_POSITION;
