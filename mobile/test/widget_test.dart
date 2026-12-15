import 'package:flutter_test/flutter_test.dart';
import 'package:network_app/util.dart';

void main() {
  test('money uses Indian digit grouping', () {
    expect(money(5000), '₹5,000');
    expect(money(123456), '₹1,23,456');
    expect(money(12345678), '₹1,23,45,678');
    expect(money(-2500), '-₹2,500');
  });

  test('shortDate formats ISO dates', () {
    expect(shortDate('2027-01-15T10:00:00'), '15 Jan 2027');
    expect(shortDate(''), '');
  });

  test('waLink keeps only digits', () {
    expect(waLink('+91 90000 00001'), 'https://wa.me/919000000001');
  });
}
