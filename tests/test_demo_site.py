"""Classic Selenium tests of the demo site (the app CrashTest is demonstrated on)."""
import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


@pytest.fixture
def driver():
    opts = webdriver.ChromeOptions()
    opts.add_argument("--headless=new")
    d = webdriver.Chrome(options=opts)
    yield d
    d.quit()


def test_menu_lists_six_snacks(driver, base_url):
    driver.get(base_url + "/demo/")
    items = driver.find_elements(By.CSS_SELECTOR, ".menu li h3")
    assert [i.text for i in items] == ["Samosa", "Sandwich", "Burger", "Cold Coffee", "Brownie", "Fries"]


def test_add_to_cart_and_place_order(driver, base_url):
    driver.get(base_url + "/demo/")
    driver.find_element(By.CSS_SELECTOR, "[data-item='Samosa']").click()
    driver.find_element(By.CSS_SELECTOR, "[data-item='Cold Coffee']").click()
    assert driver.find_element(By.ID, "cart-count").text == "2"
    driver.find_element(By.ID, "roll").send_keys("22CS041")
    driver.find_element(By.CSS_SELECTOR, "#order-form button").click()
    status = WebDriverWait(driver, 5).until(EC.visibility_of_element_located((By.ID, "order-status")))
    assert status.text.startswith("Order placed")


def test_empty_order_is_refused(driver, base_url):
    driver.get(base_url + "/demo/")
    driver.find_element(By.CSS_SELECTOR, "#order-form button").click()
    assert "Add something" in driver.find_element(By.ID, "order-status").text
