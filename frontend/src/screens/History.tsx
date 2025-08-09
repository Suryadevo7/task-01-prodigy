import React, { useEffect, useState } from 'react';
import { View, Text, FlatList, Button, Alert, StyleSheet } from 'react-native';
import client from '../api/client';
import { useAuth } from '../state/auth';

interface BookingItem {
  _id: string;
  status: string;
  parent_id: string;
  babysitter_id?: string;
  rating?: number;
}

export default function History() {
  const { role } = useAuth();
  const [items, setItems] = useState<BookingItem[]>([]);

  const load = async () => {
    const res = await client.get('/bookings/history/me');
    setItems(res.data);
  };

  useEffect(() => {
    load();
  }, []);

  const rate = async (bookingId: string, rating: number) => {
    try {
      await client.post(`/bookings/${bookingId}/rate`, { rating });
      Alert.alert('Thanks!', 'Your rating has been saved.');
      load();
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to rate');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>History</Text>
      <FlatList
        data={items}
        keyExtractor={(item) => item._id}
        renderItem={({ item }) => (
          <View style={styles.card}>
            <Text>ID: {item._id}</Text>
            <Text>Status: {item.status}</Text>
            {typeof item.rating === 'number' && <Text>Rating: {item.rating}</Text>}
            {role === 'parent' && item.status === 'confirmed' && typeof item.rating !== 'number' && (
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
                <Button title="⭐️" onPress={() => rate(item._id, 1)} />
                <Button title="⭐️⭐️" onPress={() => rate(item._id, 2)} />
                <Button title="⭐️⭐️⭐️" onPress={() => rate(item._id, 3)} />
                <Button title="⭐️⭐️⭐️⭐️" onPress={() => rate(item._id, 4)} />
                <Button title="⭐️⭐️⭐️⭐️⭐️" onPress={() => rate(item._id, 5)} />
              </View>
            )}
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  title: { fontSize: 24, fontWeight: 'bold', marginBottom: 16 },
  card: { borderWidth: 1, borderColor: '#ddd', borderRadius: 8, padding: 12, marginBottom: 12 },
});