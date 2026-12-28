Feature: List the Hedin sites
  Background:
    Given the Hedin site has the saved stock

  Scenario: Sites with their car counts
    When I list the dealers
    Then "Mercedes-Benz Hedin Automotive Lier" has 3 cars, 3 used and 3 electric
    And the dealers are sorted by number of cars
    And the central stock is listed without coordinates

  Scenario: Only electric cars are counted
    When I list the dealers with fuel "elektrisch"
    Then the site was asked to filter "fuel:=`Elektrisch`"
    And every dealer has only electric cars

  Scenario: A very large stock is counted in part
    Given the stock is copied to 600 cars
    And the page limit is 1
    When I list the dealers
    Then the result says it was truncated

  Scenario: A failing site is reported as an error
    Given the stock search fails with "HTTP 500 for x"
    When I list the dealers expecting an error
    Then the error mentions "HTTP 500"
