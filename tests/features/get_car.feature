Feature: Details of one car
  As someone comparing EVs
  I want equipment, battery, warranty and contact details of one car
  So that I know whether it is worth a visit

  Background:
    Given the Hedin site has the saved stock

  Scenario: A certified used EQB
    When I ask for car "96005594"
    Then the heat pump is "yes" from the "options list"
    And the warranty included is "2 jaar Certified garantie" in package "Mercedes-Benz Certified"
    And the dealer is "Mercedes-Benz Hedin Automotive Sint-Niklaas" at "Industriepark-Noord 2, 9100 Sint-Niklaas", phone "+32 3 777 99 99"
    And the availability is "available"
    And the battery state of health is 97 percent
    And the battery has 66.5 kWh usable from a model rule
    And the car's page was read

  Scenario: A car can be asked for by its URL
    When I ask for car "https://www.hedinautomotive.be/nl/nl/occasion/p/48683674/xpeng-g6-performance"
    Then the warranty included is "1 jaar" in package "Budget"

  Scenario: A central-stock car has no site
    When I ask for car "37368508"
    Then the car is in central stock
    And the warranty note mentions "manufacturer"

  Scenario: A car whose page is missing still has its stock facts
    When I ask for car "79797834"
    Then the car's page was not read
    And the page note mentions "could not be read"
    And the heat pump is "not mentioned"

  Scenario: A sold car is reported as not found
    When I ask for car "12345678" expecting an error
    Then the error mentions "not found"

  Scenario Outline: A wrong reference is refused
    When I ask for car "<ref>" expecting an error
    Then the error mentions "car must be"
    And the stock was not searched

    Examples:
      | ref                       |
      | abc                       |
      | https://example.com/p/x   |

  Scenario: A failing site is reported as an error
    Given the stock search fails with "network error for x"
    When I ask for car "96005594" expecting an error
    Then the error mentions "network error"
