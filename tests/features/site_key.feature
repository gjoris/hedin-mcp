Feature: Find the site's search key
  The stock is searched through the site's own public, search-only Typesense key,
  which the server reads from the overview page.

  Background:
    Given the Hedin site has the saved stock

  Scenario: The key is read from the overview page
    When I search with fuel=elektrisch
    Then the overview page was read once
    And the search used the key from the overview page

  Scenario: The built-in key is used when the overview page fails
    Given the overview page fails
    When I search with fuel=elektrisch
    Then the search used the built-in key

  Scenario: A rotated key on the page falls back to the built-in key
    Given the overview page has a key the search refuses
    When I search with fuel=elektrisch
    Then the search tried the page's key, then the built-in key
    And 13 cars are found

  Scenario: A refused built-in key is an error
    Given the overview page fails
    And the search refuses every key
    When I search with fuel=elektrisch expecting an error
    Then the error mentions "rotated its key"
