Feature: List the Hedin sites
  Background:
    Given the Hedin site has the saved stock

  Scenario: Sites with their car counts
    When I list the dealers
    Then "Mercedes-Benz Hedin Automotive Lier" has 3 cars, 3 used and 3 electric
    And the dealers are sorted by number of cars
    And the central stock is listed without coordinates

  Scenario: Address and phone of every site, read from one car page per site
    When I list the dealers with contact details
    Then "Mercedes-Benz Hedin Automotive Sint-Niklaas" is at "Industriepark-Noord 2, 9100 Sint-Niklaas", phone "+32 3 777 99 99"
    And "XPENG Hedin Automotive Maldegem" is at "Aalterbaan 203, 9990 Maldegem", phone "+32 50 89 83 30"
    And "Mercedes-Benz Hedin Automotive Lier" has a contact note
    And no car page was read for the central stock
    And at most 3 car pages were read for one site

  Scenario: Without contact details no car page is read
    When I list the dealers
    Then no car page was read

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
