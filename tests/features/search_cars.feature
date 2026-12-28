Feature: Search the Hedin stock
  As someone looking for a used EV near Mechelen
  I want to search the Hedin stock with filters and a radius
  So that I only see cars I could go and look at

  Background:
    Given the Hedin site has the saved stock

  Scenario: Used EVs within 50 km of Mechelen
    When I search with fuel=elektrisch, postcode=2800, radius_km=50
    Then the results contain "34707406" in "Lier" for 32990 euro
    And every car with a distance is within 50 km, nearest first
    And every car is used and electric
    And the site was asked to filter "state:=`Occasion` && fuel:=`Elektrisch` && attributes.voertuigsoort:=`Auto`"
    And "48683674" is not in the results
    And "64882335" is not in the results

  Scenario: A combustion car listed as electric is left out of electric searches
    Given car "64882335" is a "317 CDI PANEL VAN L2 RWD PRO" listed as electric
    When I search with condition=all, vehicle_type=all, fuel=elektrisch
    Then "64882335" is not in the results
    And the result counts 1 car with a fuel mismatch
    When I search with condition=all, vehicle_type=all
    Then "64882335" has a fuel warning

  Scenario: Vans are only returned when asked for
    When I search with condition=all, vehicle_type=commercial
    Then the site was asked to filter "attributes.voertuigsoort:=[`Bedrijf`,`Vrachtwagen`]"
    And every car is a "commercial" vehicle
    And 2 cars are found
    When I search with condition=all, vehicle_type=all
    Then 24 cars are found
    When I search with condition=all
    Then every car is a "car" vehicle

  Scenario: Price, year and mileage filters are pushed to the site
    When I search with fuel=ev, price_max=35000, year_min=2021, km_max=80000
    Then the site was asked to filter "state:=`Occasion` && fuel:=`Elektrisch` && price:>=1 && price:<=35000 && attributes.bouwjaar:>=2021 && attributes.tellerstand:<=80000 && attributes.voertuigsoort:=`Auto`"
    And every car costs at most 35000 euro, is from 2021 or later and has at most 80000 km

  Scenario: Cars without a price are left out of a price search
    Given car "79797834" has no price
    When I search with fuel=elektrisch, price_max=35000
    Then "79797834" is not in the results
    And the site was asked to filter "state:=`Occasion` && fuel:=`Elektrisch` && price:>=1 && price:<=35000 && attributes.voertuigsoort:=`Auto`"
    When I search with fuel=elektrisch
    Then "79797834" is in the results without a price

  Scenario: New cars and all cars
    When I search with condition=new
    Then every car is new
    When I search with condition=all, brand=Toyota
    Then the site was asked to filter "brand:=`Toyota` && attributes.voertuigsoort:=`Auto`"
    And 3 cars are found

  Scenario Outline: A model matches every word in the model or version
    When I search with model=<query>
    Then the site was asked to search the text "<query>"
    And every car is a "<model>"
    And <n> cars are found

    Examples:
      | query   | model | n |
      | EQA     | EQA   | 1 |
      | EQC 400 | EQC   | 2 |
      | #3      | #3    | 1 |
      | Twingo  | -     | 0 |

  Scenario: Central-stock cars have no distance but are kept within a radius
    When I search with condition=new, postcode=2800, radius_km=20
    Then "37368508" is in the results without a distance, last
    When I search with condition=new, postcode=2800, radius_km=20, include_central_stock=false
    Then "37368508" is not in the results

  Scenario: Equipment filters
    When I search with fuel=elektrisch, heat_pump=true
    Then every car has a heat pump in its listing or as standard
    And "79797834" is in the results
    When I search with condition=all, tow_hitch=true
    Then every car has tow_hitch "fitted"
    When I search with condition=all, camera_360=true
    Then every car has camera_360 "yes"

  Scenario: Reserved cars can be left out
    When I search with condition=all
    Then "85102054" is in the results
    When I search with condition=all, include_reserved=false
    Then "85102054" is not in the results

  Scenario: Without a postcode the cheapest car comes first
    When I search with condition=all
    Then the cars are sorted by price, cheapest first
    And no car has a distance

  Scenario: Large result sets are read page by page
    Given the stock is copied to 600 cars
    When I search with condition=all, limit=500
    Then 550 cars are found from 3 pages
    And 500 cars are returned

  Scenario: The page limit stops a very large read
    Given the stock is copied to 600 cars
    And the page limit is 2
    When I search with condition=all
    Then the result says it was truncated

  Scenario: The same car twice is returned once
    Given car 2 repeats car 1
    When I search with condition=all, limit=500
    Then 21 cars are found

  Scenario Outline: Wrong input is refused before the site is asked
    When I search with <args> expecting an error
    Then the error mentions "<text>"
    And the stock was not searched

    Examples:
      | args                    | text              |
      | fuel=steam              | unknown fuel      |
      | condition=old           | unknown condition |
      | radius_km=10            | needs a postcode  |
      | postcode=0000           | unknown Belgian   |
      | vehicle_type=boat       | unknown vehicle   |

  Scenario: A failing site is reported as an error
    Given the stock search fails with "HTTP 429 for x: the site is rate-limiting"
    When I search with fuel=elektrisch expecting an error
    Then the error mentions "rate-limiting"
